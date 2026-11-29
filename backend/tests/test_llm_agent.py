import json
from pathlib import Path

import httpx
import pytest
from pydantic import ValidationError
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.graph import AgentOrchestrator
from app.agent.llm_client import OpenAICompatibleLLMClient, strip_reasoning_tags
from app.agent.tool_registry import execute_registered_tool
from app.agent.tools import ToolContext
from app.core.config import Settings
from app.core.permissions import UserRole
from app.models.audit import AuditLog
from app.models.researcher import Researcher
from app.services.excel_import import ExcelImportService
from app.services.portal_api import PortalFetchResult, PortalSyncService
from app.services.report_generator import ReportGeneratorService
from tests.conftest import build_synthetic_researchers_xlsx, make_user
from tests.test_portal_sync import SAMPLE_PORTAL_PAYLOAD_V1


def _seed_data(db: Session) -> None:
    ExcelImportService().import_workbook(
        db, build_synthetic_researchers_xlsx(), "docentes.xlsx"
    )
    PortalSyncService().sync_publications(
        db,
        prefetched=PortalFetchResult(
            records=SAMPLE_PORTAL_PAYLOAD_V1,
            source_version="40",
            reported_record_count=2,
            cache_ttl_minutes=1440,
            endpoint="/api/powerbi/publications",
            forced_nocache=False,
        ),
    )


def test_llm_client_readiness_and_local_only_rgpd_guardrail() -> None:
    # Desativado por defeito
    assert OpenAICompatibleLLMClient(Settings(_env_file=None)).is_ready is False

    # Por RGPD/NIS2, endpoint externo é recusado por defeito (LLM_ALLOW_EXTERNAL_ENDPOINTS=False)
    with pytest.raises(ValidationError):
        Settings(
            llm_provider="openai_compatible",
            llm_base_url="https://api.openai.com/v1",
            llm_model="gpt-4o-mini",
            llm_api_key="sk-test-key",
        )

    # Remoto apenas permitido com opt-in explícito e API key válida (não placeholder)
    assert (
        OpenAICompatibleLLMClient(
            Settings(
                llm_provider="openai_compatible",
                llm_base_url="https://api.openai.com/v1",
                llm_model="gpt-4o-mini",
                llm_api_key="CHANGE_ME",
                llm_allow_external_endpoints=True,
            )
        ).is_ready
        is False
    )

    # Ollama local e rede privada LAN (RFC-1918) funcionam sem opt-in externo nem API key
    for local_url in (
        "http://localhost:11434/v1",
        "http://ollama:11434/v1",
        "http://192.168.1.50:11434/v1",
    ):
        assert (
            OpenAICompatibleLLMClient(
                Settings(
                    llm_provider="openai_compatible",
                    llm_base_url=local_url,
                    llm_model="qwen2.5:7b-instruct",
                    llm_api_key="",
                )
            ).is_ready
            is True
        )


def test_llm_tool_calling_executes_analytics_minimizes_payload_and_generates_reports(
    db_session: Session, tmp_path: Path
) -> None:
    _seed_data(db_session)
    direction = make_user(db_session, email="direcao@islagaia.pt", role=UserRole.DIRECTION)

    captured_requests: list[dict] = []

    def handler(request: httpx.Request) -> httpx.Response:
        req_body = json.loads(request.read().decode("utf-8"))
        captured_requests.append(req_body)

        if len(captured_requests) == 1:
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "finish_reason": "tool_calls",
                            "message": {
                                "role": "assistant",
                                "content": "",
                                "tool_calls": [
                                    {
                                        "id": "call_est_1",
                                        "type": "function",
                                        "function": {
                                            "name": "get_scientific_production_report_data",
                                            "arguments": json.dumps(
                                                {
                                                    "school_code": "EST",
                                                    "year_from": 2022,
                                                    "year_to": 2026,
                                                    "generate_reports": True,
                                                }
                                            ),
                                        },
                                    }
                                ],
                            },
                        }
                    ]
                },
            )

        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "role": "assistant",
                            "content": (
                                "A EST registou 2 publicações no período 2022–2026, ambas indexadas "
                                "em Scopus e com 17 citações acumuladas. Os relatórios PDF e Excel "
                                "foram gerados."
                            ),
                        },
                    }
                ]
            },
        )

    llm_client = OpenAICompatibleLLMClient(
        settings=Settings(
            llm_provider="openai_compatible",
            llm_base_url="http://localhost:11434/v1",
            llm_model="qwen2.5:7b-instruct",
        ),
        http_client=httpx.Client(transport=httpx.MockTransport(handler)),
    )
    orchestrator = AgentOrchestrator(reports_dir=tmp_path, llm_client=llm_client)

    result = orchestrator.handle_message(
        db_session,
        user=direction,
        message_text="Faz-me um resumo e relatórios da EST entre 2022 e 2026.",
        reference_year=2026,
    )

    assert len(captured_requests) == 2
    # Verificar minimização de dados enviados ao LLM na 2.ª chamada (sem lista bruta 'publications')
    tool_msg = next(m for m in captured_requests[1]["messages"] if m["role"] == "tool")
    tool_payload = json.loads(tool_msg["content"])
    assert "publications" not in tool_payload
    assert tool_payload["kpis"]["publications"] == 2
    assert tool_payload["kpis"]["citations"] == 17

    assert result.needs_clarification is False
    assert result.analytics_summary is not None
    assert result.analytics_summary["kpis"]["publications"] == 2
    assert result.report_bundle is not None
    assert (tmp_path / f"{result.report_bundle['report_id']}.pdf").exists()
    assert (tmp_path / f"{result.report_bundle['report_id']}.xlsx").exists()
    assert "Fontes utilizadas" in result.answer


def test_llm_tool_calling_enforces_rbac_and_falls_back_on_provider_error(
    db_session: Session, tmp_path: Path
) -> None:
    _seed_data(db_session)
    ana = db_session.scalar(select(Researcher).where(Researcher.email == "ana.silva@isla.test"))
    assert ana is not None
    faculty = make_user(
        db_session,
        email="ana.silva@islagaia.pt",
        role=UserRole.FACULTY,
        full_name="Ana Silva",
        researcher_id=ana.id,
    )

    # 1. Mesmo com LLM ativo, tentativa de docente consultar outro docente é bloqueada pelo backend
    calls = 0

    def rbac_handler(request: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        req_body = json.loads(request.read().decode("utf-8"))
        if calls == 1:
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "finish_reason": "tool_calls",
                            "message": {
                                "role": "assistant",
                                "content": "",
                                "tool_calls": [
                                    {
                                        "id": "call_find_1",
                                        "type": "function",
                                        "function": {
                                            "name": "find_researcher",
                                            "arguments": json.dumps({"query": "CCCC-2222-DDDD"}),
                                        },
                                    }
                                ],
                            },
                        }
                    ]
                },
            )
        tool_msg = next(m for m in req_body["messages"] if m["role"] == "tool")
        tool_payload = json.loads(tool_msg["content"])
        assert tool_payload["access_denied"] is True
        assert "Bruno Costa" not in tool_msg["content"]
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "role": "assistant",
                            "content": "Não tem autorização para consultar dados internos de outros docentes.",
                        },
                    }
                ]
            },
        )

    llm_client = OpenAICompatibleLLMClient(
        settings=Settings(
            llm_provider="openai_compatible",
            llm_base_url="http://localhost:11434/v1",
            llm_model="llama3.1",
        ),
        http_client=httpx.Client(transport=httpx.MockTransport(rbac_handler)),
    )
    res = AgentOrchestrator(reports_dir=tmp_path, llm_client=llm_client).handle_message(
        db_session,
        user=faculty,
        message_text="Dá-me os dados do docente CCCC-2222-DDDD",
    )
    assert "não tem autorização" in res.answer.lower()
    assert "Bruno Costa" not in res.answer

    # 2. Se o fornecedor LLM falhar (503), faz fallback limpo para o planeador determinístico
    failing_client = OpenAICompatibleLLMClient(
        settings=Settings(
            llm_provider="openai_compatible",
            llm_base_url="http://localhost:11434/v1",
            llm_model="llama3.1",
        ),
        http_client=httpx.Client(
            transport=httpx.MockTransport(lambda _req: httpx.Response(503))
        ),
    )
    fallback_res = AgentOrchestrator(reports_dir=tmp_path, llm_client=failing_client).handle_message(
        db_session,
        user=faculty,
        message_text="Mostra-me as minhas publicações",
    )
    assert fallback_res.analytics_summary is not None
    assert fallback_res.analytics_summary["kpis"]["publications"] == 1
    fallback_logs = db_session.scalars(
        select(AuditLog).where(AuditLog.action == "agent.llm.fallback")
    ).all()
    assert len(fallback_logs) == 1


def test_strip_qwen3_think_tags_and_hide_uuid_on_name_hypotheses(db_session: Session) -> None:
    # 1. Tags <think>...</think> emitidas pelo Qwen3 devem ser removidas antes de mostrar ao utilizador
    raw = "<think>\nVou analisar os indicadores da EST...\n</think>\nA EST tem 2 publicações."
    assert strip_reasoning_tags(raw) == "A EST tem 2 publicações."

    # 2. Hipóteses ambíguas por nome (2+ candidatos) em find_researcher não podem expor 'id' ao LLM
    _seed_data(db_session)
    direction = make_user(db_session, email="direcao@islagaia.pt", role=UserRole.DIRECTION)
    out = execute_registered_tool(
        name="find_researcher",
        arguments={"query": "a"},
        ctx=ToolContext(db=db_session, user=direction),
        report_generator=ReportGeneratorService(),
    )
    assert out.llm_payload["matches"] == []
    assert len(out.llm_payload["hypotheses"]) >= 2
    assert all("id" not in h for h in out.llm_payload["hypotheses"])
    assert out.llm_payload["hypotheses"][0]["requires_confirmation"] is True


def test_report_tool_accepts_ciencia_vitae_id_and_email_with_rbac(db_session: Session) -> None:
    _seed_data(db_session)
    direction = make_user(db_session, email="direcao@islagaia.pt", role=UserRole.DIRECTION)
    faculty = make_user(db_session, email="ana@islagaia.pt", role=UserRole.FACULTY)

    # 1. Direção pode passar Ciência Vitae ID diretamente e obter os KPIs exatos
    by_cv = execute_registered_tool(
        name="get_scientific_production_report_data",
        arguments={"researcher_id": "CCCC-2222-DDDD"},
        ctx=ToolContext(db=db_session, user=direction),
        report_generator=ReportGeneratorService(),
    )
    assert by_cv.analytics_summary is not None
    assert by_cv.analytics_summary["kpis"]["publications"] == 1

    # 2. Email institucional exato também funciona
    by_email = execute_registered_tool(
        name="get_scientific_production_report_data",
        arguments={"researcher_id": "bruno.costa@isla.test"},
        ctx=ToolContext(db=db_session, user=direction),
        report_generator=ReportGeneratorService(),
    )
    assert by_email.analytics_summary is not None
    assert by_email.analytics_summary["kpis"]["publications"] == 1

    # 3. Docente continua bloqueado (RBAC) ao passar Ciência Vitae ID de outro docente
    denied = execute_registered_tool(
        name="get_scientific_production_report_data",
        arguments={"researcher_id": "CCCC-2222-DDDD"},
        ctx=ToolContext(db=db_session, user=faculty),
        report_generator=ReportGeneratorService(),
    )
    assert denied.llm_payload.get("access_denied") is True
    assert denied.analytics_summary is None

    # 4. Nome ambíguo (2+ candidatos) continua a ser recusado (sem UUID exposto)
    unconfirmed = execute_registered_tool(
        name="get_scientific_production_report_data",
        arguments={"researcher_id": "a"},
        ctx=ToolContext(db=db_session, user=direction),
        report_generator=ReportGeneratorService(),
    )
    assert "error" in unconfirmed.llm_payload
    assert unconfirmed.llm_payload.get("requires_confirmation") is True
    assert unconfirmed.analytics_summary is None


def test_ungrounded_llm_answer_without_tool_call_triggers_deterministic_fallback(
    db_session: Session,
    tmp_path: Path,
) -> None:
    _seed_data(db_session)
    direction = make_user(db_session, email="direcao.guard@islagaia.pt", role=UserRole.DIRECTION)

    # Simula um LLM que responde "0 publicações" sem chamar nenhuma ferramenta
    hallucinating_client = OpenAICompatibleLLMClient(
        settings=Settings(
            _env_file=None,
            llm_provider="openai_compatible",
            llm_base_url="http://localhost:11434/v1",
            llm_model="qwen2.5:7b",
        ),
        http_client=httpx.Client(
            transport=httpx.MockTransport(
                lambda _req: httpx.Response(
                    200,
                    json={
                        "choices": [
                            {
                                "finish_reason": "stop",
                                "message": {
                                    "role": "assistant",
                                    "content": "A EST tem 0 publicações registadas em 2024.",
                                },
                            }
                        ]
                    },
                )
            )
        ),
    )
    res = AgentOrchestrator(reports_dir=tmp_path, llm_client=hallucinating_client).handle_message(
        db_session,
        user=direction,
        message_text="Resume a produção científica da EST em 2024.",
    )
    # Guardrail rejeita a alucinação e devolve os KPIs reais em SQL (1 publicação da EST em 2024)
    assert res.analytics_summary is not None
    assert res.analytics_summary["kpis"]["publications"] == 1
    assert "0 publicações" not in res.answer


def test_chat_stream_emits_stage_meta_delta_and_done(
    db_session: Session,
    tmp_path: Path,
) -> None:
    _seed_data(db_session)
    direction = make_user(db_session, email="direcao.stream@islagaia.pt", role=UserRole.DIRECTION)
    offline = OpenAICompatibleLLMClient(Settings(_env_file=None, llm_provider="deterministic"))
    events = list(
        AgentOrchestrator(reports_dir=tmp_path, llm_client=offline).handle_message_stream(
            db_session,
            user=direction,
            message_text="Resume a produção científica da EST em 2024.",
            reference_year=2026,
        )
    )
    event_names = [e["event"] for e in events]
    assert "stage" in event_names
    assert "meta" in event_names
    assert "delta" in event_names
    assert event_names[-1] == "done"
    done_data = events[-1]["data"]
    assert done_data["conversation_id"]
    assert done_data["message_id"]
    assert "EST" in done_data["answer"]


def test_stream_allows_natural_llm_followup_explanation_without_hardcoded_clarify(
    db_session: Session,
    tmp_path: Path,
) -> None:
    _seed_data(db_session)
    direction = make_user(db_session, email="direcao.natural@islagaia.pt", role=UserRole.DIRECTION)

    # 1. Primeiro turno: cria contexto da conversa com um scope anterior
    offline = OpenAICompatibleLLMClient(Settings(_env_file=None, llm_provider="deterministic"))
    first = AgentOrchestrator(reports_dir=tmp_path, llm_client=offline).handle_message(
        db_session,
        user=direction,
        message_text="Gera um relatório sobre o docente CCCC-2222-DDDD",
        reference_year=2026,
    )

    # 2. Segundo turno (seguimento livre): LLM explica a origem das citações sem chamar ferramenta
    natural_client = OpenAICompatibleLLMClient(
        settings=Settings(
            _env_file=None,
            llm_provider="openai_compatible",
            llm_base_url="http://localhost:11434/v1",
            llm_model="qwen2.5:7b",
        ),
        http_client=httpx.Client(
            transport=httpx.MockTransport(
                lambda _req: httpx.Response(
                    200,
                    json={
                        "choices": [
                            {
                                "finish_reason": "stop",
                                "message": {
                                    "role": "assistant",
                                    "content": "As 14 citações resultam da soma do campo Numero de Citações no Portal Científico.",
                                },
                            }
                        ]
                    },
                )
            )
        ),
    )
    events = list(
        AgentOrchestrator(reports_dir=tmp_path, llm_client=natural_client).handle_message_stream(
            db_session,
            user=direction,
            message_text="Sim mas de onde o portal cientifico assume que o valor de citações é 14?",
            conversation_id=first.conversation_id,
            reference_year=2026,
        )
    )
    done = events[-1]["data"]
    assert "Numero de Citações" in done["answer"]
    assert "Para garantir resultados rigorosos" not in done["answer"]


def test_stream_blocks_hallucinated_count_after_find_researcher_only(
    db_session: Session,
    tmp_path: Path,
) -> None:
    _seed_data(db_session)
    direction = make_user(db_session, email="direcao.guard2@islagaia.pt", role=UserRole.DIRECTION)

    calls = 0

    def only_find_handler(_req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "finish_reason": "tool_calls",
                            "message": {
                                "role": "assistant",
                                "content": "",
                                "tool_calls": [
                                    {
                                        "id": "call_1",
                                        "type": "function",
                                        "function": {
                                            "name": "find_researcher",
                                            "arguments": json.dumps({"query": "Bruno Costa"}),
                                        },
                                    }
                                ],
                            },
                        }
                    ]
                },
            )
        # LLM para aqui e inventa "6 publicações" sem chamar get_scientific_production_report_data
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "role": "assistant",
                            "content": "O docente Bruno Costa tem 6 publicações registradas.",
                        },
                    }
                ]
            },
        )

    bad_client = OpenAICompatibleLLMClient(
        settings=Settings(
            _env_file=None,
            llm_provider="openai_compatible",
            llm_base_url="http://localhost:11434/v1",
            llm_model="qwen2.5:7b",
        ),
        http_client=httpx.Client(transport=httpx.MockTransport(only_find_handler)),
    )
    events = list(
        AgentOrchestrator(reports_dir=tmp_path, llm_client=bad_client).handle_message_stream(
            db_session,
            user=direction,
            message_text="quantas publicações tem o prof bruno?",
            reference_year=2026,
        )
    )
    meta = next(e["data"] for e in events if e["event"] == "meta")
    assert meta["analytics_summary"]["kpis"]["publications"] == 1
    assert "6 publicações" not in events[-1]["data"]["answer"]


def test_stream_blocks_speculated_email_when_rbac_denied(
    db_session: Session,
    tmp_path: Path,
) -> None:
    _seed_data(db_session)
    student = make_user(db_session, email="aluno.rbac@islagaia.pt", role=UserRole.STUDENT)

    calls = 0

    def denied_then_speculate(_req: httpx.Request) -> httpx.Response:
        nonlocal calls
        calls += 1
        if calls == 1:
            return httpx.Response(
                200,
                json={
                    "choices": [
                        {
                            "finish_reason": "tool_calls",
                            "message": {
                                "role": "assistant",
                                "content": "",
                                "tool_calls": [
                                    {
                                        "id": "call_1",
                                        "type": "function",
                                        "function": {
                                            "name": "find_researcher",
                                            "arguments": json.dumps({"query": "Bruno Costa"}),
                                        },
                                    }
                                ],
                            },
                        }
                    ]
                },
            )
        return httpx.Response(
            200,
            json={
                "choices": [
                    {
                        "finish_reason": "stop",
                        "message": {
                            "role": "assistant",
                            "content": "Não tenho autorização, mas o email deve ser bruno.fake@islagaia.pt.",
                        },
                    }
                ]
            },
        )

    spec_client = OpenAICompatibleLLMClient(
        settings=Settings(
            _env_file=None,
            llm_provider="openai_compatible",
            llm_base_url="http://localhost:11434/v1",
            llm_model="qwen2.5:7b",
        ),
        http_client=httpx.Client(transport=httpx.MockTransport(denied_then_speculate)),
    )
    events = list(
        AgentOrchestrator(reports_dir=tmp_path, llm_client=spec_client).handle_message_stream(
            db_session,
            user=student,
            message_text="Mostra-me o email do docente Bruno Costa",
            reference_year=2026,
        )
    )
    ans = events[-1]["data"]["answer"]
    assert "@" not in ans or "bruno.fake" not in ans
    assert "não tem autorização" in ans.lower()


def test_find_researcher_matches_non_contiguous_first_and_last_name(
    db_session: Session,
) -> None:
    from app.models.researcher import Researcher

    db_session.add(
        Researcher(
            name="Jorge Manuel Pereira Duque",
            normalized_name="jorge manuel pereira duque",
            ciencia_vitae_id="FD15-6377-8559",
            email="jorge.duque@islagaia.pt",
            category="Teacher",
            school_code_raw="EST",
        )
    )
    db_session.commit()
    direction = make_user(db_session, email="dir.duque@islagaia.pt", role=UserRole.DIRECTION)

    from app.agent.tools import find_researcher

    res = find_researcher(ToolContext(db=db_session, user=direction), "Jorge Duque")
    assert len(res["matches"]) == 1
    assert res["matches"][0]["name"] == "Jorge Manuel Pereira Duque"


def test_report_tool_treats_isla_school_code_as_institutional_scope(
    db_session: Session,
) -> None:
    _seed_data(db_session)
    direction = make_user(db_session, email="dir.isla@islagaia.pt", role=UserRole.DIRECTION)
    out = execute_registered_tool(
        name="get_scientific_production_report_data",
        arguments={"school_code": "ISLA"},
        ctx=ToolContext(db=db_session, user=direction),
        report_generator=ReportGeneratorService(),
    )
    assert out.analytics_summary is not None
    assert out.analytics_summary["kpis"]["publications"] == 2
