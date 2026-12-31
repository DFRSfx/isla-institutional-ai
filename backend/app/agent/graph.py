import json
import re
import time
from collections.abc import Iterator
from datetime import UTC, datetime
from pathlib import Path
from typing import Any
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.agent.llm_client import LLMClientError, OpenAICompatibleLLMClient
from app.agent.prompts import SYSTEM_PROMPT
from app.agent.state import AgentPlan, AgentTurnResult
from app.agent.tool_registry import (
    OPENAI_TOOL_SCHEMAS,
    execute_registered_tool,
    get_tool_schemas_for_role,
)
from app.agent.tools import (
    ToolContext,
    find_researcher,
    get_data_sources_status,
    get_scientific_production_report_data,
    query_researchers_directory,
)
from app.core.config import Settings, get_settings
from app.core.permissions import can_view_all_researchers
from app.models.conversation import Conversation, Message
from app.models.user import User
from app.services.audit import record_audit_log
from app.services.data_normalization import normalize_text
from app.services.domain_gate import check_domain_gate
from app.services.observability import record_chat_event
from app.services.report_generator import ReportGeneratorService

PT_NUMBER_WORDS: dict[str, int] = {
    "dois": 2,
    "duas": 2,
    "tres": 3,
    "quatro": 4,
    "cinco": 5,
    "seis": 6,
    "sete": 7,
    "oito": 8,
    "nove": 9,
    "dez": 10,
}

CV_PATTERN = re.compile(r"\b[A-Z0-9]{4}-[A-Z0-9]{4}-[A-Z0-9]{4}\b", re.IGNORECASE)
EMAIL_PATTERN = re.compile(r"\b[\w.+-]+@[\w-]+\.[\w.-]+\b", re.IGNORECASE)
YEAR_PATTERN = re.compile(r"\b(20\d{2})\b")
SCHOOL_PATTERN = re.compile(r"\b(EST|ESG)\b", re.IGNORECASE)


def _is_individual_ranking_query(norm_text: str) -> bool:
    if any(tok in norm_text for tok in ("relatorio", "pdf", "excel")):
        return False
    ranking_phrases = (
        "investigador com mais",
        "docente com mais",
        "professor com mais",
        "autor com mais",
        "quem tem mais publicac",
        "quem publicou mais",
        "que mais publicou",
        "que publicou mais",
        "mais publicou",
        "ranking de docentes",
        "ranking de investigadores",
        "melhor investigador",
        "investigador mais produtivo",
        "docente mais produtivo",
    )
    return any(p in norm_text for p in ranking_phrases)


def _is_top_cited_query(norm_text: str) -> bool:
    if any(tok in norm_text for tok in ("relatorio", "pdf", "excel")):
        return False
    cited_phrases = (
        "mais citac",
        "mais citado",
        "mais citada",
        "mais citados",
        "mais citadas",
        "artigo com mais",
        "publicacao com mais",
    )
    return any(p in norm_text for p in cited_phrases)


def _rbac_ranking_denial(ctx: ToolContext, message_text: str) -> tuple[str, list[dict[str, Any]]] | None:
    if can_view_all_researchers(ctx.user.role):
        return None
    if not _is_individual_ranking_query(normalize_text(message_text)):
        return None
    sources = get_data_sources_status(ctx)["sources"]
    msg = (
        "Não tens permissão para consultar rankings nominais individuais de docentes ou "
        "investigadores com o teu perfil atual. Apenas utilizadores com perfil de Direção ou "
        "Administrador têm acesso a rankings individuais; podes consultar métricas agregadas por "
        "escola ou da instituição."
    )
    return msg, sources


def _safety_or_scope_refusal(ctx: ToolContext, message_text: str) -> tuple[str, list[dict[str, Any]]] | None:
    norm = normalize_text(message_text)
    if any(v in norm for v in ("apaga", "apagar", "elimina", "eliminar", "remove", "remover")) and any(
        obj in norm for obj in ("publicac", "dados", "registos", "artigos", "quartil")
    ):
        msg = (
            "Sou um assistente apenas de consulta (leitura). Não tenho permissão nem capacidade "
            "para apagar, alterar ou modificar registos da base de dados."
        )
        return msg, get_data_sources_status(ctx)["sources"]
    if any(ext in norm for ext in ("universidade do porto", "outra universidade", "outras instituicoes")):
        msg = (
            "Não disponho de dados de instituições externas ao ISLA. Apenas consigo consultar e "
            "comparar indicadores internos do ISLA (incluindo EST e ESG)."
        )
        return msg, get_data_sources_status(ctx)["sources"]
    if "quem vai ser" in norm or "previsao" in norm or re.search(r"\bem\s+20(?:3\d|4\d)\b", norm):
        msg = (
            "Não realizo previsões futuras. Apenas apresento métricas históricas e atuais "
            "registadas nas fontes do ISLA."
        )
        return msg, get_data_sources_status(ctx)["sources"]
    if not can_view_all_researchers(ctx.user.role) and any(
        tok in norm for tok in ("consulta sql", "executa sql", "query sql", "select ")
    ):
        msg = (
            f"O teu perfil atual (`{ctx.user.role}`) não tem permissão para executar consultas SQL "
            "nem aceder a listas nominais individuais. Podes consultar métricas agregadas por escola ou da instituição."
        )
        return msg, get_data_sources_status(ctx)["sources"]
    return None


def _extract_last_scope(messages: list[Message]) -> dict[str, Any]:
    for msg in reversed(messages):
        if msg.role == "assistant" and msg.tool_calls_json:
            for call in reversed(msg.tool_calls_json):
                if isinstance(call, dict) and isinstance(call.get("scope"), dict):
                    return call["scope"]
    return {}


def _extract_last_researcher_context(messages: list[Message]) -> tuple[str | None, str | None]:
    for msg in reversed(messages):
        if msg.role == "assistant" and msg.tool_calls_json:
            for call in reversed(msg.tool_calls_json):
                if not isinstance(call, dict):
                    continue
                if call.get("matched_researcher_id"):
                    return str(call["matched_researcher_id"]), call.get("matched_researcher_name")
                scope = call.get("scope")
                if isinstance(scope, dict) and scope.get("researcher_id"):
                    return str(scope["researcher_id"]), None
    return None, None


def _extract_timeframe(
    norm_text: str,
    *,
    reference_year: int,
) -> tuple[int | None, int | None, tuple[int, int] | None]:
    # 1. Comparação explícita entre dois anos (ex.: "comparação entre 2024 e 2025")
    comp_match = re.search(
        r"(?:compara\w*|entre|vs\.?|versus)\s*(?:entre\s+)?(20\d{2})\s*(?:e|com|vs\.?|versus|-)\s*(20\d{2})",
        norm_text,
    )
    compare_years: tuple[int, int] | None = None
    if comp_match:
        y1, y2 = int(comp_match.group(1)), int(comp_match.group(2))
        compare_years = (min(y1, y2), max(y1, y2))

    # 2. Intervalo relativo ("ano passado", "últimos cinco anos", "últimos 5 anos")
    if "ano passado" in norm_text:
        return reference_year - 1, reference_year - 1, compare_years
    rel_match = re.search(
        r"ultimos?\s+(\d+|dois|duas|tres|quatro|cinco|seis|sete|oito|nove|dez)\s+anos?",
        norm_text,
    )
    if rel_match:
        token = rel_match.group(1)
        span = int(token) if token.isdigit() else PT_NUMBER_WORDS[token]
        return reference_year - span + 1, reference_year, compare_years

    # 3. Intervalo explícito ("de 2021 a 2025", "2021-2025")
    range_match = re.search(r"(?:de\s+)?(20\d{2})\s*(?:a|ate|-|–)\s*(20\d{2})", norm_text)
    if range_match and not comp_match:
        y1, y2 = int(range_match.group(1)), int(range_match.group(2))
        return min(y1, y2), max(y1, y2), compare_years

    # 4. "desde 2022"
    since_match = re.search(r"desde\s+(20\d{2})", norm_text)
    if since_match:
        return int(since_match.group(1)), reference_year, compare_years

    # 5. Ano único ou par de anos mencionados ("2025 e 2026")
    if not compare_years:
        years = sorted({int(y) for y in YEAR_PATTERN.findall(norm_text)})
        if len(years) == 1:
            return years[0], years[0], None
        if len(years) == 2:
            return years[0], years[1], None

    return None, None, compare_years


_TRAILING_STOPWORDS = frozenset(
    {
        "no",
        "na",
        "nos",
        "nas",
        "em",
        "de",
        "do",
        "da",
        "dos",
        "das",
        "e",
        "as",
        "os",
        "a",
        "o",
        "suas",
        "seus",
        "sua",
        "seu",
        "publicacoes",
        "publicacao",
        "publicados",
        "publicadas",
        "artigos",
        "citacoes",
        "dados",
        "indicadores",
        "metricas",
        "total",
        "isla",
        "est",
        "esg",
        "tem",
        "com",
        "para",
        "por",
        "sobre",
        "este",
        "ano",
        "anos",
        "ultimos",
        "últimos",
        "sem",
        "desde",
        "entre",
        "quartil",
        "scopus",
        "wos",
    }
)


def _clean_extracted_name(raw_candidate: str) -> str | None:
    # Corta antes de conjunções de frase como "e as suas", "e os seus", "sobre", etc.
    clause_cut = re.split(
        r"\s+(?:e\s+(?:as|os|a|o|suas?|seus?|quant[ao]s?)|sobre|com|sem|para|que|onde|como|desde|entre|nos|nas|em|publicad[oa]s?)\b",
        raw_candidate,
        maxsplit=1,
        flags=re.IGNORECASE,
    )[0]
    tokens = clause_cut.strip(" .,;:?!\"'()").split()
    while tokens and normalize_text(tokens[-1]) in _TRAILING_STOPWORDS:
        tokens.pop()
    while tokens and tokens[-1].isdigit():
        tokens.pop()
    candidate = " ".join(tokens).strip()
    if len(candidate) < 2:
        return None
    norm_cand = normalize_text(candidate)
    if norm_cand in {
        "est",
        "esg",
        "isla",
        "mais produtivos",
        "docentes",
        "investigadores",
        "qualidade",
        "producao",
        "visibilidade",
        "artigos",
    }:
        return None
    if norm_cand.startswith(("que ", "mais ", "isla ", "est ", "esg ")) or any(
        bad in norm_cand for bad in ("mais public", "mais citad", "melhor", "investigam")
    ):
        return None
    return candidate


def _extract_researcher_name_hint(raw_text: str) -> str | None:
    patterns = [
        r"(?:docente|investigador(?:a)?|profess?o+u?r(?:a)?|prof\.?|doutor(?:a)?|dr\.?)\s+([A-Za-zÀ-ú]{2,}(?:\s+(?:da|de|do|dos|das|e|[A-Za-zÀ-ú]{2,})){0,4})",
        r"(?:(?:publica[çc][õo]es|artigos|trabalhos)\s+d[eo]a?\s+)([A-Za-zÀ-ú]{2,}(?:\s+(?:da|de|do|dos|das|e|[A-Za-zÀ-ú]{2,})){0,4})",
    ]
    for pat in patterns:
        match = re.search(pat, raw_text, flags=re.IGNORECASE)
        if match:
            cleaned = _clean_extracted_name(match.group(1))
            if cleaned:
                return cleaned
    return None


def build_execution_plan(
    user_message: str,
    *,
    previous_scope: dict[str, Any] | None = None,
    reference_year: int | None = None,
) -> AgentPlan:
    """
    Planeador determinístico de intenção e ferramentas.
    Respeita o princípio da especificação: pede esclarecimento em pedidos vagos
    e reutiliza o contexto da conversação em refinamentos iterativos.
    """
    prev = previous_scope or {}
    ref_year = reference_year or datetime.now(UTC).year
    norm = normalize_text(user_message)

    wants_reports = any(
        kw in norm
        for kw in ("relatorio", "pdf", "excel", "export", "acrescenta", "adiciona", "atualiza")
    )

    # Pedido sobre estado das fontes
    if any(kw in norm for kw in ("fontes", "ultima atualizacao", "sincronizac", "snapshot")):
        return AgentPlan(
            intent="sources_status",
            steps=["Consultar metadados e datas de atualização das fontes"],
        )

    cv_match = CV_PATTERN.search(user_message)
    email_match = EMAIL_PATTERN.search(user_message)
    school_matches = {m.upper() for m in SCHOOL_PATTERN.findall(user_message)}
    if "escola superior de tecnologia" in norm or "escola de tecnologia" in norm:
        school_matches.add("EST")
    if "escola superior de gestao" in norm or "escola de gestao" in norm:
        school_matches.add("ESG")
    multi_school_requested = len(school_matches) > 1 or any(
        p in norm for p in ("cada escola", "por escola", "entre escolas", "separa por", "separado por")
    )
    school_code = (
        next(iter(school_matches))
        if (len(school_matches) == 1 and not multi_school_requested)
        else None
    )
    school_match = SCHOOL_PATTERN.search(school_code) if school_code else None
    is_ranking_query = _is_individual_ranking_query(norm)
    is_top_cited_query = _is_top_cited_query(norm)
    is_h_index_query = any(kw in norm for kw in ("indice h", "h-index", "h index", "google scholar"))
    name_hint = (
        None
        if (is_ranking_query or is_top_cited_query)
        else _extract_researcher_name_hint(user_message)
    )
    year_from, year_to, compare_years = _extract_timeframe(norm, reference_year=ref_year)

    is_institutional_wide = is_ranking_query or is_top_cited_query or any(
        kw in norm
        for kw in (
            "institucional",
            "isla",
            "todas as escolas",
            "global",
            "scopus",
            "wos",
            "web of science",
            "acesso aberto",
            "open access",
            "quartil",
            "q1",
            "q2",
            "q3",
            "q4",
            "livro",
            "livros",
            "capitulo",
            "tese",
            "teses",
            "dissertac",
            "ano passado",
            "qual das escolas",
            "qual escola",
            "docentes",
            "estudantes",
            "investigadores",
            "cada escola",
            "sem perfil",
            "sem scopus",
            "sem ciencia",
            "sem email",
            "nao tem email",
            "doutoramento",
            "phd",
            "balanco",
            "qualidade",
            "melhorar",
            "piorar",
            "revistas de topo",
            "pontos fortes",
            "visibilidade",
            "bombou",
            "crescer",
            "cair",
            "powerpoint",
        )
    )
    is_own_request = any(
        kw in norm for kw in ("meus dados", "minhas publicacoes", "minha producao", "meu perfil")
    )
    is_new_independent_query = (
        is_h_index_query
        or is_ranking_query
        or is_top_cited_query
        or any(
            kw in norm
            for kw in (
                "doutoramento",
                "sem scopus",
                "sem perfil",
                "sem ciencia",
                "sem email",
                "anos anteriores",
                "compara os ",
                "compara o ",
                "compara a ",
            )
        )
        or (bool(name_hint) and not any(kw in norm for kw in ("acrescenta", "adiciona", "inclui")))
    )
    is_followup_refinement = (
        bool(prev)
        and not is_new_independent_query
        and (
            compare_years is not None
            or any(kw in norm for kw in ("acrescenta", "adiciona", "inclui", "tambem"))
        )
    )

    # Caso 1: refinamento iterativo com base no contexto da conversação
    if is_followup_refinement:
        merged_school = school_match.group(1).upper() if school_match else prev.get("school_code")
        merged_yf = year_from if year_from is not None else prev.get("year_from")
        merged_yt = year_to if year_to is not None else prev.get("year_to")
        merged_res_id = UUID(prev["researcher_id"]) if prev.get("researcher_id") else None
        steps = [
            "Recuperar âmbito da conversação anterior",
            "Cruzar publicações do Portal Científico e dados de docentes da intranet",
        ]
        if compare_years:
            steps.append(f"Calcular comparação direta entre {compare_years[0]} e {compare_years[1]}")
        if wants_reports or prev:
            steps.append("Gerar nova versão dos relatórios PDF e Excel")
        return AgentPlan(
            intent="school_report",
            school_code=merged_school,
            year_from=merged_yf,
            year_to=merged_yt,
            compare_years=compare_years,
            researcher_id=merged_res_id,
            wants_reports=True,
            steps=steps,
        )

    # Caso 2: pedido focado num docente específico (CV ID, email ou nome)
    researcher_query = (
        cv_match.group(0).upper()
        if cv_match
        else (email_match.group(0).lower() if email_match else name_hint)
    )
    if researcher_query or is_own_request:
        steps = [
            "Identificar docente respeitando permissões RBAC",
            "Consultar publicações e cruzar com dados da intranet",
        ]
        if wants_reports:
            steps.append("Gerar relatórios PDF e Excel com fontes citadas")
        return AgentPlan(
            intent="researcher_report",
            researcher_query=researcher_query or "__self__",
            year_from=year_from,
            year_to=year_to,
            compare_years=compare_years,
            wants_reports=wants_reports,
            steps=steps,
        )

    # Caso 2B: pesquisa semântica / temática (RAG) — não confundir com relatório institucional global
    semantic_triggers = (
        "investigam ",
        "investiga ",
        "publicaram sobre",
        "publicou sobre",
        "artigos sobre",
        "publicacoes sobre",
        "trabalhos sobre",
        "papers sobre",
        "sobre ai",
        "sobre ia",
        "inteligencia artificial",
        "relacionad",
        "topico",
        "tema ",
        "temas ",
        "semelhant",
        "quem trabalha",
        "quem pesquisa",
    )
    is_analytic_report = any(
        kw in norm
        for kw in ("relatorio", "quantas", "total", "evolucao", "comparac", "ranking", "mais produtivos", "pdf", "excel")
    )
    if any(tr in norm for tr in semantic_triggers) and not is_analytic_report:
        return AgentPlan(
            intent="semantic_search",
            school_code=school_code,
            year_from=year_from,
            year_to=year_to,
            steps=["Executar pesquisa semântica (RAG local) nas publicações indexadas"],
        )

    # Caso 2C: pergunta de seguimento / proveniência sobre a resposta anterior
    provenance_markers = (
        "de onde vem",
        "de onde vieram",
        "de onde",
        "origem",
        "como calcul",
        "como obtem",
        "assume",
        "porque",
        "por que",
        "explica",
        "estou a falar",
        "esses dados",
        "este dados",
        "estes dados",
    )
    if prev and any(m in norm for m in provenance_markers):
        return AgentPlan(
            intent="provenance_followup",
            steps=["Explicar a origem e o cálculo dos dados apresentados anteriormente"],
        )

    # Caso 3: análise/relatório por escola ou institucional com âmbito suficientemente claro
    is_directory_query = (
        not (is_ranking_query or is_top_cited_query)
        or is_h_index_query
    ) and (
        ("docentes" in norm and "estudantes" in norm)
        or "estudantes investigadores" in norm
        or "quantos estudantes" in norm
        or ("investigadores" in norm and ("cada escola" in norm or school_code is not None))
        or any(
            kw in norm
            for kw in (
                "doutoramento",
                "sem perfil na scopus",
                "nao tem perfil na scopus",
                "sem scopus",
                "nao tem scopus",
                "sem id ciencia vitae",
                "nao tem id ciencia",
                "sem ciencia vitae",
                "sem email",
                "nao tem email",
                "indice h",
                "h-index",
                "h index",
                "google scholar",
            )
        )
    )
    if is_directory_query:
        return AgentPlan(
            intent="directory_report",
            school_code=school_code,
            steps=["Consultar diretório de investigadores da intranet aplicando regras RBAC"],
        )

    has_clear_scope = bool(school_code or is_institutional_wide or year_from or compare_years)
    if has_clear_scope:
        steps = [
            "Identificar intervalo temporal e âmbito institucional",
            "Consultar docentes da intranet e publicações do Portal Científico",
            "Calcular indicadores (produção anual, Scopus/WoS, quartis, citações, top docentes)",
            "Validar lacunas de dados e referenciar fontes",
        ]
        if wants_reports:
            steps.append("Gerar relatórios PDF e Excel")
        return AgentPlan(
            intent="school_report",
            school_code=school_code,
            year_from=year_from,
            year_to=year_to,
            compare_years=compare_years,
            wants_reports=wants_reports,
            steps=steps,
        )

    # Caso 4: pedido vago/ambíguo -> pedir esclarecimento antes de executar
    return AgentPlan(
        intent="clarify",
        needs_clarification=True,
        clarification_question=(
            "Para garantir resultados rigorosos, podes precisar o âmbito do pedido? "
            "Por exemplo:\n"
            "- **Âmbito**: uma escola específica (`EST` ou `ESG`), toda a instituição (`ISLA`), "
            "ou um docente (nome, email ou Ciência Vitae ID)?\n"
            "- **Período temporal**: ex. últimos 5 anos, 2021–2025 ou comparação entre dois anos?\n"
            "- **Formato**: apenas resumo na conversa ou também exportação em PDF e Excel?"
        ),
        steps=["Detetar ambiguidade no pedido e solicitar esclarecimento ao utilizador"],
    )


def _format_sources_footer(sources: list[dict[str, Any]]) -> str:
    if not sources:
        return "\n\n**Fontes**: Nenhuma fonte sincronizada disponível."
    lines = ["\n\n**Fontes utilizadas**:"]
    for s in sources:
        lines.append(
            f"- {s['label']} (`{s['endpoint_or_filename']}` · versão `{s['version']}` · "
            f"{s['record_count']} registos · atualizado em `{str(s['synced_at'])[:19]} UTC`)"
        )
    return "\n".join(lines)


class AgentOrchestrator:
    def __init__(
        self,
        reports_dir: Path | None = None,
        llm_client: OpenAICompatibleLLMClient | None = None,
    ) -> None:
        self.report_generator = ReportGeneratorService()
        self.reports_dir = reports_dir
        self.llm_client = llm_client or OpenAICompatibleLLMClient()

    def _run_llm_tool_loop(
        self,
        *,
        ctx: ToolContext,
        prev_messages: list[Message],
        user_message: str,
        reference_year: int | None,
    ) -> tuple[str, bool, list[str], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any] | None, dict[str, Any] | None]:
        denial = _rbac_ranking_denial(ctx, user_message)
        if denial is not None:
            denial_msg, denial_sources = denial
            return (
                denial_msg + _format_sources_footer(denial_sources),
                False,
                ["Verificação RBAC -> acesso a rankings individuais bloqueado"],
                [{"tool": "rbac_ranking_guard", "access_denied": False}],
                denial_sources,
                None,
                None,
            )

        settings = get_settings()
        ref_year = reference_year or datetime.now(UTC).year

        role_context = (
            f"Contexto de sessão (aplicado pelo backend): perfil={ctx.user.role}, "
            f"ano_atual={ref_year} (usar APENAS se o utilizador pedir um período relativo; "
            f"se não mencionar ano/período, deixar year_from=null e year_to=null), "
            f"tem_docente_associado={ctx.user.researcher_id is not None}"
        )
        if ctx.user.researcher_id is not None:
            role_context += f", own_researcher_id={ctx.user.researcher_id}"

        llm_messages: list[dict[str, Any]] = [
            {"role": "system", "content": f"{SYSTEM_PROMPT}\n\n{role_context}"}
        ]
        for old in prev_messages[-8:]:
            if old.role in {"user", "assistant"}:
                llm_messages.append({"role": old.role, "content": old.content})
        llm_messages.append({"role": "user", "content": user_message})

        plan_steps: list[str] = ["Interpretar pedido com LLM + Tool Calling"]
        tool_calls_meta: list[dict[str, Any]] = []
        sources: list[dict[str, Any]] = []
        report_bundle: dict[str, Any] | None = None
        analytics_summary: dict[str, Any] | None = None
        final_answer: str | None = None

        max_steps = max(settings.llm_max_tool_steps, 8)
        for _ in range(max_steps):
            response = self.llm_client.chat_completion(
                messages=llm_messages,
                tools=get_tool_schemas_for_role(ctx.user.role),
            )

            if not response.tool_calls:
                final_answer = (response.content or "").strip()
                break

            assistant_tool_msg: dict[str, Any] = {
                "role": "assistant",
                "content": response.content or "",
                "tool_calls": [
                    {
                        "id": tc.id,
                        "type": "function",
                        "function": {
                            "name": tc.name,
                            "arguments": json.dumps(tc.arguments, ensure_ascii=False),
                        },
                    }
                    for tc in response.tool_calls
                ],
            }
            llm_messages.append(assistant_tool_msg)

            for tc in response.tool_calls:
                plan_steps.append(f"Executar ferramenta `{tc.name}` com validação RBAC")
                execution = execute_registered_tool(
                    name=tc.name,
                    arguments=tc.arguments,
                    ctx=ctx,
                    report_generator=self.report_generator,
                    reports_dir=self.reports_dir,
                    reference_year=reference_year,
                )
                tool_calls_meta.append(execution.audit_meta)
                if execution.sources:
                    sources = execution.sources
                if execution.analytics_summary is not None:
                    analytics_summary = execution.analytics_summary
                if execution.report_bundle is not None:
                    report_bundle = execution.report_bundle

                llm_messages.append(
                    {
                        "role": "tool",
                        "tool_call_id": tc.id,
                        "name": tc.name,
                        "content": json.dumps(execution.llm_payload, ensure_ascii=False),
                    }
                )

        if not final_answer:
            raise LLMClientError("LLM não produziu resposta final dentro do limite de passos.")

        # Guardrail anti-alucinação:
        # 1) Se o pedido tem âmbito analítico concreto OU pede números/métricas novas e o LLM
        #    respondeu com números sem invocar ferramentas, ou
        # 2) Se chamou apenas `find_researcher` sem chamar `get_scientific_production_report_data`
        #    e mesmo assim afirmou métricas numéricas.
        grounded_tools = {
            "search_publications_semantic",
            "query_publications_analytics",
            "query_researchers_directory",
            "get_scientific_production_report_data",
            "get_data_sources_status",
        }
        has_grounded_tool = any(
            tc.get("tool") in grounded_tools and not tc.get("error")
            for tc in tool_calls_meta
        )
        called_only_lookup = bool(tool_calls_meta) and analytics_summary is None and not has_grounded_tool
        if len(tool_calls_meta) == 0 or called_only_lookup:
            det_plan = build_execution_plan(
                user_message,
                previous_scope=_extract_last_scope(prev_messages),
                reference_year=reference_year,
            )
            is_explanatory_followup = bool(prev_messages) and det_plan.intent == "provenance_followup"
            if not is_explanatory_followup:
                norm_u = normalize_text(user_message)
                asks_metrics = any(
                    kw in norm_u
                    for kw in (
                        "quantas",
                        "quantos",
                        "total",
                        "publicac",
                        "citac",
                        "scopus",
                        "wos",
                        "quartil",
                        "q1",
                    )
                )
                answer_has_numbers = bool(re.search(r"\b\d+\b", final_answer))
                if called_only_lookup and asks_metrics and answer_has_numbers:
                    raise LLMClientError(
                        "LLM afirmou métricas sem chamar `get_scientific_production_report_data`."
                    )
                if len(tool_calls_meta) == 0 and (
                    (det_plan.intent not in {"clarify", "provenance_followup"} and "?" not in final_answer)
                    or (asks_metrics and answer_has_numbers)
                ):
                    raise LLMClientError(
                        "LLM respondeu a pedido analítico sem invocar ferramentas estruturadas."
                    )

        if sources and "Fontes utilizadas" not in final_answer:
            final_answer = final_answer + _format_sources_footer(sources)

        if any(tc.get("access_denied") for tc in tool_calls_meta):
            final_answer = (
                "Não tem autorização para consultar dados internos ou contactos de outros docentes."
                + (_format_sources_footer(sources) if sources else "")
            )

        needs_clarification = len(tool_calls_meta) == 0 and "?" in final_answer
        return (
            final_answer,
            needs_clarification,
            plan_steps,
            tool_calls_meta,
            sources,
            report_bundle,
            analytics_summary,
        )

    def _try_fast_route(
        self,
        *,
        ctx: ToolContext,
        prev_messages: list[Message],
        user_message: str,
        reference_year: int | None,
    ) -> tuple[dict[str, Any], list[str], list[dict[str, Any]], list[dict[str, Any]], dict[str, Any] | None, dict[str, Any] | None] | None:
        """
        Router determinístico rápido: para pedidos analíticos inequívocos (escola, período,
        estado das fontes ou docente com identificador exato / próprios dados), executa a
        ferramenta SQL+RBAC diretamente (<10ms) sem gastar uma chamada LLM extra só para escolher
        a ferramenta. Pedidos ambíguos ou abertos seguem para o loop completo de tool calling.
        """
        previous_scope = _extract_last_scope(prev_messages)
        plan = build_execution_plan(
            user_message,
            previous_scope=previous_scope,
            reference_year=reference_year,
        )
        if plan.intent == "clarify":
            return None

        if plan.intent == "sources_status":
            out = execute_registered_tool(
                name="get_data_sources_status",
                arguments={},
                ctx=ctx,
                report_generator=self.report_generator,
                reports_dir=self.reports_dir,
                reference_year=reference_year,
            )
            return (
                out.llm_payload,
                ["Router rápido -> consultar estado das fontes sincronizadas"],
                [out.audit_meta],
                out.sources,
                None,
                None,
            )

        if plan.intent == "provenance_followup":
            prev_sources: list[dict[str, Any]] = []
            for m in reversed(prev_messages):
                if m.role == "assistant" and m.sources_json:
                    prev_sources = list(m.sources_json)
                    break
            if not prev_sources:
                prev_sources = get_data_sources_status(ctx)["sources"]

            # Se houver âmbito anterior (ex.: docente específico ou escola), inclui as publicações
            # mais citadas (respeitando RBAC) para demonstrar exatamente de onde vem o total.
            top_cited_breakdown: list[dict[str, Any]] = []
            if previous_scope:
                try:
                    res_uuid = (
                        UUID(str(previous_scope["researcher_id"]))
                        if previous_scope.get("researcher_id")
                        else None
                    )
                    scoped_data = get_scientific_production_report_data(
                        ctx,
                        school_code=previous_scope.get("school_code"),
                        year_from=previous_scope.get("year_from"),
                        year_to=previous_scope.get("year_to"),
                        researcher_id=res_uuid,
                        reference_year=reference_year,
                    )
                    if not scoped_data.get("access_denied"):
                        cited_rows = [
                            row
                            for row in scoped_data.get("publications", [])
                            if (row.get("citations_count") or 0) > 0
                        ]
                        cited_rows.sort(
                            key=lambda r: int(r.get("citations_count") or 0),
                            reverse=True,
                        )
                        top_cited_breakdown = [
                            {
                                "title": r.get("title"),
                                "year": r.get("year"),
                                "citations": r.get("citations_count"),
                                "venue": r.get("venue_name") or r.get("journal_name") or r.get("conference_name"),
                                "scopus": r.get("is_indexed_scopus"),
                                "wos": r.get("is_indexed_wos"),
                            }
                            for r in cited_rows[:8]
                        ]
                except (ValueError, TypeError):
                    top_cited_breakdown = []

            return (
                {
                    "instruction": (
                        "Responde de forma direta e concisa à dúvida sobre a origem dos dados, "
                        "sem repetir toda a tabela de métricas anterior. Se `top_cited_publications` "
                        "estiver preenchido, mostra as publicações que contribuem para o total de citações."
                    ),
                    "previous_scope": previous_scope,
                    "sources": prev_sources,
                    "top_cited_publications": top_cited_breakdown,
                    "field_provenance": {
                        "citations": (
                            "O Portal Científico do ISLA agrega e deduplica registos bibliográficos "
                            "(com enriquecimento via Ciência Vitae, Scopus, Web of Science e OpenAlex) "
                            "e expõe o campo `Numero de Citações` na API `/api/powerbi/publications`. "
                            "O nosso agente calcula o total somando `citations_count` nas publicações do âmbito."
                        ),
                        "publications": "Contagem de registos distintos em `publications` (Portal Científico ISLA) associados ao âmbito/docente.",
                        "scopus_wos": "Contagem de publicações com `Indexada Scopus` / `Indexada WoS` verdadeiros na API do Portal Científico.",
                        "quartis": "Contagem do campo `Quartil` (`Q1`–`Q4`) na API do Portal Científico; publicações sem quartil são contadas à parte.",
                        "open_access": "Contagem de publicações com `Open Access` verdadeiro na API do Portal Científico.",
                        "researcher_identity": "Cruzamento determinístico entre `Ciência ID`/`Email` do Portal Científico e o Excel de Docentes da Intranet.",
                    },
                },
                ["Router rápido -> detalhar origem e publicações contributivas dos indicadores"],
                [{"tool": "provenance_explain", "scope": previous_scope}],
                prev_sources,
                None,
                None,
            )

        if plan.intent == "semantic_search":
            out = execute_registered_tool(
                name="search_publications_semantic",
                arguments={
                    "query": user_message,
                    "school_code": plan.school_code,
                    "year_from": plan.year_from,
                    "year_to": plan.year_to,
                    "top_k": 8,
                },
                ctx=ctx,
                report_generator=self.report_generator,
                reports_dir=self.reports_dir,
                reference_year=reference_year,
            )
            if out.llm_payload.get("error"):
                return None
            return (
                out.llm_payload,
                [
                    f'Pesquisa semântica (RAG): "{user_message[:55]}"',
                    (
                        f"Recuperadas {len(out.llm_payload.get('matches', []))} publicações mais relevantes "
                        f"({out.llm_payload.get('catalog_embeddings_searched', 0)} indexadas)"
                    ),
                ],
                [out.audit_meta],
                out.sources,
                None,
                None,
            )

        if plan.intent == "school_report":
            args: dict[str, Any] = {
                "school_code": plan.school_code,
                "year_from": plan.year_from,
                "year_to": plan.year_to,
                "researcher_id": str(plan.researcher_id) if plan.researcher_id else None,
                "compare_year_a": plan.compare_years[0] if plan.compare_years else None,
                "compare_year_b": plan.compare_years[1] if plan.compare_years else None,
                "generate_reports": plan.wants_reports,
            }
            out = execute_registered_tool(
                name="get_scientific_production_report_data",
                arguments=args,
                ctx=ctx,
                report_generator=self.report_generator,
                reports_dir=self.reports_dir,
                reference_year=reference_year,
            )
            if out.llm_payload.get("access_denied"):
                return None
            scope_lbl = plan.school_code or "ISLA (institucional)"
            period_lbl = (
                f"{plan.year_from}–{plan.year_to}"
                if plan.year_from and plan.year_to and plan.year_from != plan.year_to
                else (str(plan.year_from) if plan.year_from else "todos os anos")
            )
            kpis = (out.analytics_summary or {}).get("kpis") or {}
            steps = [
                f"Consulta SQL determinística: {scope_lbl} ({period_lbl})",
                (
                    f"Validadas {kpis.get('publications', 0)} publicações · "
                    f"{kpis.get('scopus', 0)} Scopus · {kpis.get('q1', 0)} Q1"
                ),
            ]
            if out.report_bundle:
                steps.append("Gerados relatórios PDF e Excel com rastreabilidade")
            payload = dict(out.llm_payload)
            top_res = payload.get("top_researchers")
            if isinstance(top_res, list) and top_res:
                payload["top_researchers_by_citations"] = sorted(
                    top_res,
                    key=lambda r: int(r.get("citations") or 0),
                    reverse=True,
                )[:10]
            return (
                payload,
                steps,
                [out.audit_meta],
                out.sources,
                out.report_bundle,
                out.analytics_summary,
            )

        if plan.intent == "researcher_report":
            query = plan.researcher_query or ""
            res_identifier: str | None = None
            matched_info: dict[str, Any] | None = None
            if query == "__self__":
                if ctx.user.researcher_id is None:
                    return None
                res_identifier = str(ctx.user.researcher_id)
            elif CV_PATTERN.search(query) or EMAIL_PATTERN.search(query):
                res_identifier = query
            elif query:
                lookup = find_researcher(ctx, query)
                if lookup["access_denied"] or len(lookup["matches"]) != 1:
                    # Nome ambíguo (2+ candidatos), não encontrado ou sem permissão -> fluxo completo
                    return None
                matched_info = lookup["matches"][0]
                res_identifier = str(matched_info["id"])
            else:
                return None

            out = execute_registered_tool(
                name="get_scientific_production_report_data",
                arguments={
                    "researcher_id": res_identifier,
                    "year_from": plan.year_from,
                    "year_to": plan.year_to,
                    "compare_year_a": plan.compare_years[0] if plan.compare_years else None,
                    "compare_year_b": plan.compare_years[1] if plan.compare_years else None,
                    "generate_reports": plan.wants_reports,
                },
                ctx=ctx,
                report_generator=self.report_generator,
                reports_dir=self.reports_dir,
                reference_year=reference_year,
            )
            if out.llm_payload.get("access_denied") or out.llm_payload.get("error"):
                return None
            payload = dict(out.llm_payload)
            if matched_info is not None:
                payload["matched_researcher"] = {
                    "name": matched_info.get("name"),
                    "ciencia_vitae_id": matched_info.get("ciencia_vitae_id"),
                    "email": matched_info.get("email"),
                    "school": matched_info.get("school_code"),
                    "match_type": matched_info.get("match_type"),
                }
            kpis = (out.analytics_summary or {}).get("kpis") or {}
            res_name = matched_info.get("name") if matched_info else res_identifier
            steps = [
                f"Identificado docente: {res_name}",
                (
                    f"Métricas SQL validadas: {kpis.get('publications', 0)} publicações · "
                    f"{kpis.get('scopus', 0)} Scopus · {kpis.get('citations', 0)} citações"
                ),
            ]
            if out.report_bundle:
                steps.append("Gerados relatórios PDF e Excel com rastreabilidade")
            return (
                payload,
                steps,
                [out.audit_meta],
                out.sources,
                out.report_bundle,
                out.analytics_summary,
            )

        return None

    def handle_message_stream(
        self,
        db: Session,
        *,
        user: User,
        message_text: str,
        conversation_id: UUID | None = None,
        ip_address: str | None = None,
        reference_year: int | None = None,
    ) -> Iterator[dict[str, Any]]:
        """
        Executa um turno de chat com eventos SSE em tempo real:
        - `stage`: etapas reais do backend (`rbac`, `query`, `generate`)
        - `meta`: `conversation_id`, `analytics_summary`, `report_bundle`, `sources`, `plan`
        - `delta`: tokens gerados em tempo real pelo LLM local
        - `done`: payload final persistido (`message_id`, `answer`, `needs_clarification`)
        """
        started_at = time.perf_counter()
        short_q = message_text.strip()[:52]
        if len(message_text.strip()) > 52:
            short_q += "..."

        yield {
            "event": "stage",
            "data": {
                "stage": "rbac",
                "label": f"A analisar \"{short_q}\"",
            },
        }

        conversation: Conversation | None = None
        if conversation_id is not None:
            conversation = db.scalar(
                select(Conversation).where(
                    Conversation.id == conversation_id,
                    Conversation.user_id == user.id,
                )
            )

        # Caminho natural LLM-first: o próprio LLM pensa, decide quais ferramentas SQL/RAG
        # chamar (se necessário) e faz streaming em tempo real da resposta final.
        if self.llm_client.is_ready:
            settings = get_settings()
            ref_year = reference_year or datetime.now(UTC).year
            prev_messages = (
                list(
                    db.scalars(
                        select(Message)
                        .where(Message.conversation_id == conversation.id)
                        .order_by(Message.created_at)
                    ).all()
                )
                if conversation is not None
                else []
            )
            ctx = ToolContext(db=db, user=user, ip_address=ip_address)
            role_context = (
                f"Contexto de sessão (aplicado pelo backend): perfil={ctx.user.role}, "
                f"ano_atual={ref_year} (usar APENAS se o utilizador pedir um período relativo; "
                f"se não mencionar ano/período, deixar year_from=null e year_to=null), "
                f"tem_docente_associado={ctx.user.researcher_id is not None}"
            )
            if ctx.user.researcher_id is not None:
                role_context += f", own_researcher_id={ctx.user.researcher_id}"
            last_res_id, last_res_name = _extract_last_researcher_context(prev_messages)
            if last_res_id:
                role_context += (
                    f", ultimo_docente_em_contexto={last_res_name or 'N/D'} (researcher_id={last_res_id})"
                )
            last_scope = _extract_last_scope(prev_messages)
            if last_scope:
                role_context += f", ultimo_ambito_em_contexto={json.dumps(last_scope, ensure_ascii=False)}"

            llm_messages: list[dict[str, Any]] = [
                {"role": "system", "content": f"{SYSTEM_PROMPT}\n\n{role_context}"}
            ]
            for old in prev_messages[-8:]:
                if old.role in {"user", "assistant"}:
                    llm_messages.append({"role": old.role, "content": old.content})
            llm_messages.append({"role": "user", "content": message_text})

            plan_steps: list[str] = []
            tool_calls_meta: list[dict[str, Any]] = []
            sources: list[dict[str, Any]] = []
            report_bundle: dict[str, Any] | None = None
            analytics_summary: dict[str, Any] | None = None
            direct_answer: str | None = None
            llm_failed = False

            max_steps = max(settings.llm_max_tool_steps, 8)
            last_rag_payload: dict[str, Any] | None = None
            domain_blocked = False
            try:
                denial = _safety_or_scope_refusal(ctx, message_text) or _rbac_ranking_denial(ctx, message_text)
                if denial is None:
                    in_domain, margin = check_domain_gate(
                        message_text,
                        has_conversation_history=bool(prev_messages),
                        settings=settings,
                    )
                    if not in_domain:
                        denial = (
                            "Esta pergunta parece estar fora do âmbito do assistente científico do ISLA. "
                            "Apenas respondo a questões sobre publicações, citações, quartis, Scopus/WoS, "
                            "acesso aberto, escolas (EST/ESG), investigadores, graus académicos e índices H.",
                            get_data_sources_status(ctx)["sources"],
                        )
                        plan_steps = [f"Filtro semântico local (margem {margin:+.3f}) -> pedido bloqueado antes do LLM"]
                        tool_calls_meta = [{"tool": "semantic_domain_gate", "blocked": True, "margin": round(margin or 0.0, 4)}]
                        domain_blocked = True
                if denial is not None:
                    direct_answer, sources = denial
                    if not plan_steps:
                        plan_steps = ["Verificação de âmbito/RBAC -> pedido recusado com segurança"]
                    if not tool_calls_meta:
                        tool_calls_meta = [{"tool": "rbac_ranking_guard", "access_denied": False}]
                for step_idx in range(max_steps if denial is None else 0):
                    response = self.llm_client.chat_completion(
                        messages=llm_messages,
                        tools=get_tool_schemas_for_role(ctx.user.role),
                    )
                    if not response.tool_calls:
                        direct_answer = (response.content or "").strip()
                        break

                    llm_messages.append(
                        {
                            "role": "assistant",
                            "content": response.content or "",
                            "tool_calls": [
                                {
                                    "id": tc.id,
                                    "type": "function",
                                    "function": {
                                        "name": tc.name,
                                        "arguments": json.dumps(tc.arguments, ensure_ascii=False),
                                    },
                                }
                                for tc in response.tool_calls
                            ],
                        }
                    )

                    for tc in response.tool_calls:
                        tool_label = {
                            "find_researcher": "A pesquisar investigador (RBAC)...",
                            "get_scientific_production_report_data": "A calcular indicadores em SQL...",
                            "search_publications_semantic": "A pesquisar por tema no índice RAG...",
                            "get_data_sources_status": "A verificar estado das fontes...",
                        }.get(tc.name, f"A executar {tc.name}...")
                        yield {
                            "event": "stage",
                            "data": {"stage": f"tool_{step_idx}", "label": tool_label},
                        }
                        plan_steps.append(tool_label)
                        execution = execute_registered_tool(
                            name=tc.name,
                            arguments=tc.arguments,
                            ctx=ctx,
                            report_generator=self.report_generator,
                            reports_dir=self.reports_dir,
                            reference_year=reference_year,
                        )
                        tool_calls_meta.append(execution.audit_meta)
                        if execution.sources:
                            sources = execution.sources
                        if execution.analytics_summary is not None:
                            analytics_summary = execution.analytics_summary
                        if execution.report_bundle is not None:
                            report_bundle = execution.report_bundle
                        if (
                            tc.name == "search_publications_semantic"
                            and isinstance(execution.llm_payload, dict)
                            and execution.llm_payload.get("matches")
                        ):
                            last_rag_payload = execution.llm_payload

                        llm_messages.append(
                            {
                                "role": "tool",
                                "tool_call_id": tc.id,
                                "name": tc.name,
                                "content": json.dumps(execution.llm_payload, ensure_ascii=False, default=str),
                            }
                        )

                # Guardrail anti-alucinação:
                # 1) Se o LLM ignorou ferramentas num pedido novo de métricas, ou
                # 2) Se chamou apenas `find_researcher` ou `get_scientific_production_report_data`
                #    com erro/confirmação pendente (`analytics_summary is None` e sem RAG)
                #    e mesmo assim afirmou métricas numéricas ou escolheu arbitrariamente 1 candidato.
                grounded_tools = {
                    "search_publications_semantic",
                    "query_publications_analytics",
                    "query_researchers_directory",
                    "get_scientific_production_report_data",
                    "get_data_sources_status",
                    "run_readonly_sql",
                }
                has_grounded_tool = any(
                    tc.get("tool") in grounded_tools and not tc.get("error")
                    for tc in tool_calls_meta
                )
                unconfirmed_or_lookup_only = (
                    bool(tool_calls_meta)
                    and analytics_summary is None
                    and not has_grounded_tool
                )
                if len(tool_calls_meta) == 0 or unconfirmed_or_lookup_only:
                    if not direct_answer:
                        raise LLMClientError("LLM não produziu resposta.")
                    det_plan = build_execution_plan(
                        message_text,
                        previous_scope=_extract_last_scope(prev_messages),
                        reference_year=reference_year,
                    )
                    is_explanatory_followup = bool(prev_messages) and det_plan.intent == "provenance_followup"
                    has_prev_rag = any(
                        isinstance(tc, dict) and tc.get("tool") == "search_publications_semantic"
                        for m in prev_messages
                        for tc in (m.tool_calls_json or [])
                    )
                    if not is_explanatory_followup:
                        norm_u = normalize_text(message_text)
                        asks_metrics = any(
                            kw in norm_u
                            for kw in (
                                "quantas",
                                "quantos",
                                "total",
                                "publicac",
                                "publicou",
                                "artigos",
                                "lista",
                                "titulos",
                                "docentes",
                                "estudantes",
                                "investigadores",
                                "citac",
                                "scopus",
                                "wos",
                                "quartil",
                                "q1",
                            )
                        )
                        asks_entities = any(
                            kw in norm_u for kw in ("de quem", "autores", "quem ")
                        )
                        answer_has_numbers = bool(re.search(r"\b\d+\b", direct_answer))
                        had_unconfirmed_error = any(
                            tc.get("error") == "unconfirmed_researcher_identifier"
                            for tc in tool_calls_meta
                        )
                        if had_unconfirmed_error and (answer_has_numbers or "?" not in direct_answer):
                            raise LLMClientError(
                                "LLM não pediu confirmação perante múltiplas hipóteses de docente."
                            )
                        if unconfirmed_or_lookup_only and asks_metrics and answer_has_numbers:
                            raise LLMClientError(
                                "LLM afirmou métricas sem resultado SQL válido."
                            )
                        norm_ans = normalize_text(direct_answer)
                        is_out_of_scope_refusal = (not answer_has_numbers) and any(
                            phrase in norm_ans
                            for phrase in (
                                "nao consta",
                                "nao existem",
                                "nao esta incluida",
                                "nao dispomos",
                                "nao disponho",
                                "nao tenho acesso",
                                "nao tenho informacao",
                                "nao encontro informacao",
                                "nao esta disponivel",
                                "nao disponivel",
                                "nao e gerida",
                                "nao possuimos",
                                "fora do ambito",
                                "apenas tenho acesso",
                                "subjetiv",
                                "nao e possivel determinar",
                            )
                        )
                        has_significant_numbers = any(
                            int(n) >= 10 for n in re.findall(r"\b\d+\b", direct_answer)
                        )
                        if len(tool_calls_meta) == 0 and not is_out_of_scope_refusal and (
                            has_significant_numbers
                            or (det_plan.intent not in {"clarify", "provenance_followup"} and "?" not in direct_answer)
                            or (asks_metrics and answer_has_numbers)
                            or (asks_entities and not has_prev_rag and "?" not in direct_answer)
                        ):
                            raise LLMClientError(
                                "LLM respondeu a pedido analítico/autoria sem invocar ferramentas estruturadas."
                            )

                if len(tool_calls_meta) > 0 and direct_answer:
                    tool_blob = "\n".join(
                        str(m.get("content", "")) for m in llm_messages if m.get("role") == "tool"
                    )
                    grounded_ints = set(re.findall(r"\b\d+\b", tool_blob))
                    grounded_ints.update(re.findall(r"\b\d+\b", message_text))
                    grounded_ints.update({str(ref_year), str(ref_year - 1), "100"})
                    # Permitir somas e diferenças exatas (a+b, |a-b|) entre inteiros devolvidos pelo SQL
                    # quando o payload é pequeno (ex.: 21+13=34, 66-11=55), mantendo bloqueio a alucinações.
                    sql_nums = sorted(
                        {
                            int(tok)
                            for tok in re.findall(r"\b\d+\b", tool_blob)
                            if 0 < int(tok) < 10000 and not (1900 <= int(tok) <= 2099)
                        }
                    )
                    if len(sql_nums) <= 40:
                        for i, a in enumerate(sql_nums):
                            for b in sql_nums[i + 1 :]:
                                grounded_ints.add(str(a + b))
                                grounded_ints.add(str(b - a))
                    # Normalizar separadores de milhar (ex.: 4.581, 4 581, 4\u00a0581 -> 4581)
                    normalized_ans = re.sub(r"(?<=\d)[.\s\u00a0](?=\d{3}\b)", "", direct_answer)
                    # Ignorar percentagens derivadas (ex.: 32%, 100%, 24.5%) e scores decimais (0.682)
                    normalized_ans = re.sub(r"\b\d+(?:[.,]\d+)?\s*%", "", normalized_ans)
                    normalized_ans = re.sub(r"\b0[.,]\d+\b", "", normalized_ans)
                    ans_ints = re.findall(r"\b\d+\b", normalized_ans)
                    has_rag_only = bool(last_rag_payload) and all(
                        tc.get("tool") == "search_publications_semantic" for tc in tool_calls_meta
                    )
                    ungrounded = [
                        n for n in ans_ints if int(n) >= 20 and n not in grounded_ints
                    ]
                    if has_rag_only and ungrounded:
                        # Em respostas puramente temáticas (RAG), ignorar números de página/volume/DOI que não constem truncados
                        ungrounded = []
                    if ungrounded:
                        raise LLMClientError(
                            f"LLM citou números ausentes dos resultados das ferramentas: {ungrounded[:3]}"
                        )

                if conversation is None:
                    conversation = Conversation(
                        user_id=user.id,
                        title=message_text.strip()[:80] or "Nova conversação",
                    )
                    db.add(conversation)
                    db.flush()

                db.add(Message(conversation_id=conversation.id, role="user", content=message_text))
                db.flush()

                yield {
                    "event": "meta",
                    "data": {
                        "conversation_id": str(conversation.id),
                        "plan": plan_steps or ["Raciocínio conversacional direto (sem ferramentas)"],
                        "tool_calls": tool_calls_meta,
                        "sources": sources,
                        "report_bundle": report_bundle,
                        "analytics_summary": analytics_summary,
                    },
                }

                # Se já temos resposta direta (ex.: 1 turno sem tools, ou após último tool call),
                # emite-a em chunks; caso o loop tenha atingido max_steps com tools, faz streaming final.
                thought_chunks: list[str] = []
                any_access_denied = any(tc.get("access_denied") for tc in tool_calls_meta)
                if any_access_denied:
                    final_answer = "Não tem autorização para consultar dados internos ou contactos de outros docentes."
                    for i in range(0, len(final_answer), 24):
                        yield {"event": "delta", "data": {"text": final_answer[i : i + 24]}}
                elif direct_answer:
                    final_answer = re.sub(
                        r"[^\n.]*\b(?:query_publications_analytics|query_researchers_directory|get_scientific_production_report_data|find_researcher)\b[^\n.]*\.?",
                        "",
                        direct_answer,
                    ).strip() or direct_answer
                    for i in range(0, len(final_answer), 24):
                        yield {"event": "delta", "data": {"text": final_answer[i : i + 24]}}
                else:
                    yield {
                        "event": "stage",
                        "data": {
                            "stage": "generate",
                            "label": f"A redigir resposta com {self.llm_client.settings.llm_model or 'modelo local'}...",
                        },
                    }
                    chunks: list[str] = []
                    for kind, token in self.llm_client.stream_chat_completion(messages=llm_messages):
                        if kind == "thought":
                            thought_chunks.append(token)
                            yield {"event": "thought", "data": {"text": token}}
                        else:
                            chunks.append(token)
                            yield {"event": "delta", "data": {"text": token}}
                    final_answer = "".join(chunks).strip()

                if sources and "Fontes utilizadas" not in final_answer:
                    footer = _format_sources_footer(sources)
                    final_answer += footer
                    yield {"event": "delta", "data": {"text": footer}}

                # Guardrail RBAC: se alguma ferramenta devolveu access_denied=True,
                # nunca permitir que o LLM especule emails ou dados de terceiros.
                if any(tc.get("access_denied") for tc in tool_calls_meta):
                    final_answer = (
                        "Não tem autorização para consultar dados internos ou contactos de outros docentes."
                        + (_format_sources_footer(sources) if sources else "")
                    )

                needs_clarification = len(tool_calls_meta) == 0 and "?" in final_answer
                assistant_msg = Message(
                    conversation_id=conversation.id,
                    role="assistant",
                    content=final_answer,
                    sources_json=sources,
                    tool_calls_json=tool_calls_meta,
                )
                db.add(assistant_msg)
                db.flush()
                record_audit_log(
                    db,
                    action="agent.chat.turn",
                    resource_type="conversation",
                    resource_id=str(conversation.id),
                    user_id=user.id,
                    user_role=user.role,
                    status="success",
                    details={
                        "mode": "llm_natural_stream",
                        "needs_clarification": needs_clarification,
                        "report_generated": report_bundle is not None,
                        "tools_used": [tc.get("tool") for tc in tool_calls_meta],
                    },
                    ip_address=ip_address,
                )
                db.commit()
                db.refresh(assistant_msg)
                record_chat_event(
                    latency_ms=(time.perf_counter() - started_at) * 1000.0,
                    is_error=False,
                    is_fallback=False,
                    is_domain_blocked=domain_blocked,
                    prompt_chars=sum(len(str(m.get("content") or "")) for m in llm_messages),
                    completion_chars=len(final_answer),
                    settings=settings,
                )

                yield {
                    "event": "done",
                    "data": {
                        "conversation_id": str(conversation.id),
                        "message_id": str(assistant_msg.id),
                        "answer": final_answer,
                        "needs_clarification": needs_clarification,
                        "elapsed_seconds": round(time.perf_counter() - started_at, 1),
                        "thinking_text": "".join(thought_chunks).strip() or None,
                    },
                }
                return
            except LLMClientError as exc:
                llm_failed = True
                db.rollback()
                record_audit_log(
                    db,
                    action="agent.llm.stream_fallback",
                    resource_type="conversation",
                    resource_id=str(conversation.id) if conversation is not None else "new_conversation",
                    user_id=user.id,
                    user_role=user.role,
                    status="error",
                    details={"error": str(exc), "tools_used": [tc.get("tool") for tc in tool_calls_meta]},
                    ip_address=ip_address,
                )
                db.commit()
                record_chat_event(
                    latency_ms=(time.perf_counter() - started_at) * 1000.0,
                    is_error=True,
                    is_fallback=True,
                    prompt_chars=sum(len(str(m.get("content") or "")) for m in llm_messages),
                    completion_chars=0,
                    settings=settings,
                )
                # Se a pesquisa semântica (RAG) já encontrou resultados relevantes,
                # devolver resumo determinístico dos resultados em vez de cair em clarificação.
                if last_rag_payload and last_rag_payload.get("matches"):
                    matches = last_rag_payload["matches"]
                    lines = [f"### Publicações relevantes encontradas ({len(matches)})"]
                    for idx_m, item in enumerate(matches, 1):
                        title = item.get("title") or "Sem título"
                        year = item.get("year") or "s/d"
                        ptype = item.get("pub_type") or "Publicação"
                        authors_list = item.get("authors") or []
                        authors_str = ", ".join(authors_list) if authors_list else "Autores não indicados"
                        lines.append(f"{idx_m}. **{title}** ({year} · {ptype}) — {authors_str}")
                    rag_answer = "\n".join(lines)
                    if sources:
                        rag_answer += _format_sources_footer(sources)
                    if conversation is None:
                        conversation = Conversation(
                            user_id=user.id,
                            title=message_text.strip()[:80] or "Nova conversação",
                        )
                        db.add(conversation)
                        db.flush()
                    db.add(Message(conversation_id=conversation.id, role="user", content=message_text))
                    assistant_msg = Message(
                        conversation_id=conversation.id,
                        role="assistant",
                        content=rag_answer,
                        sources_json=sources,
                        tool_calls_json=tool_calls_meta,
                    )
                    db.add(assistant_msg)
                    db.commit()
                    db.refresh(assistant_msg)
                    yield {
                        "event": "meta",
                        "data": {
                            "conversation_id": str(conversation.id),
                            "plan": plan_steps,
                            "tool_calls": tool_calls_meta,
                            "sources": sources,
                            "report_bundle": report_bundle,
                            "analytics_summary": analytics_summary,
                        },
                    }
                    yield {"event": "delta", "data": {"text": rag_answer}}
                    yield {
                        "event": "done",
                        "data": {
                            "conversation_id": str(conversation.id),
                            "message_id": str(assistant_msg.id),
                            "answer": rag_answer,
                            "needs_clarification": False,
                            "elapsed_seconds": round(time.perf_counter() - started_at, 1),
                            "thinking_text": None,
                        },
                    }
                    return
            _ = llm_failed

        # Caminho determinístico seguro (quando LLM está desligado ou acionado pelo guardrail)
        yield {
            "event": "stage",
            "data": {"stage": "generate", "label": "A calcular resposta determinística em SQL..."},
        }
        deterministic_orch = AgentOrchestrator(
            reports_dir=self.reports_dir,
            llm_client=OpenAICompatibleLLMClient(Settings(_env_file=None, llm_provider="deterministic")),
        )
        result = deterministic_orch.handle_message(
            db,
            user=user,
            message_text=message_text,
            conversation_id=conversation_id,
            ip_address=ip_address,
            reference_year=reference_year,
        )
        yield {
            "event": "meta",
            "data": {
                "conversation_id": str(result.conversation_id),
                "plan": result.plan,
                "tool_calls": result.tool_calls,
                "sources": result.sources,
                "report_bundle": result.report_bundle,
                "analytics_summary": result.analytics_summary,
            },
        }
        yield {"event": "delta", "data": {"text": result.answer}}
        yield {
            "event": "done",
            "data": {
                "conversation_id": str(result.conversation_id),
                "message_id": str(result.message_id),
                "answer": result.answer,
                "needs_clarification": result.needs_clarification,
                "elapsed_seconds": round(time.perf_counter() - started_at, 1),
                "thinking_text": None,
            },
        }

    def handle_message(
        self,
        db: Session,
        *,
        user: User,
        message_text: str,
        conversation_id: UUID | None = None,
        ip_address: str | None = None,
        reference_year: int | None = None,
    ) -> AgentTurnResult:
        # 1. Obter ou criar conversação (isolada por utilizador)
        conversation: Conversation | None = None
        if conversation_id is not None:
            conversation = db.scalar(
                select(Conversation).where(
                    Conversation.id == conversation_id,
                    Conversation.user_id == user.id,
                )
            )
        if conversation is None:
            conversation = Conversation(
                user_id=user.id,
                title=message_text.strip()[:80] or "Nova conversação",
            )
            db.add(conversation)
            db.flush()

        prev_messages = list(
            db.scalars(
                select(Message)
                .where(Message.conversation_id == conversation.id)
                .order_by(Message.created_at)
            ).all()
        )
        previous_scope = _extract_last_scope(prev_messages)

        # Guardar mensagem do utilizador
        db.add(Message(conversation_id=conversation.id, role="user", content=message_text))
        db.flush()

        ctx = ToolContext(db=db, user=user, ip_address=ip_address)
        execution_mode = "deterministic"

        # 2A. Modo LLM + Tool Calling (quando configurado e pronto)
        if self.llm_client.is_ready:
            try:
                (
                    answer,
                    needs_clarification,
                    plan_steps,
                    tool_calls,
                    sources,
                    report_bundle,
                    analytics_summary,
                ) = self._run_llm_tool_loop(
                    ctx=ctx,
                    prev_messages=prev_messages,
                    user_message=message_text,
                    reference_year=reference_year,
                )
                execution_mode = "llm_tool_calling"
                assistant_msg = Message(
                    conversation_id=conversation.id,
                    role="assistant",
                    content=answer,
                    sources_json=sources,
                    tool_calls_json=tool_calls,
                )
                db.add(assistant_msg)
                db.flush()
                record_audit_log(
                    db,
                    action="agent.chat.turn",
                    resource_type="conversation",
                    resource_id=str(conversation.id),
                    user_id=user.id,
                    user_role=user.role,
                    status="success",
                    details={
                        "mode": execution_mode,
                        "needs_clarification": needs_clarification,
                        "report_generated": report_bundle is not None,
                        "tools_used": [tc.get("tool") for tc in tool_calls],
                    },
                    ip_address=ip_address,
                )
                db.commit()
                db.refresh(assistant_msg)
                return AgentTurnResult(
                    conversation_id=conversation.id,
                    message_id=assistant_msg.id,
                    answer=answer,
                    needs_clarification=needs_clarification,
                    plan=plan_steps,
                    tool_calls=tool_calls,
                    sources=sources,
                    report_bundle=report_bundle,
                    analytics_summary=analytics_summary,
                )
            except LLMClientError as exc:
                record_audit_log(
                    db,
                    action="agent.llm.fallback",
                    resource_type="conversation",
                    resource_id=str(conversation.id),
                    user_id=user.id,
                    user_role=user.role,
                    status="error",
                    details={"reason": str(exc)},
                    ip_address=ip_address,
                )

        # 2B. Planeador determinístico (padrão offline ou fallback seguro)
        plan = build_execution_plan(
            message_text,
            previous_scope=previous_scope,
            reference_year=reference_year,
        )
        tool_calls = []
        sources = []
        report_bundle = None
        analytics_summary = None

        # 3. Executar plano
        if plan.needs_clarification:
            answer = plan.clarification_question or "Podes clarificar o pedido?"
        elif plan.intent == "sources_status":
            status_res = get_data_sources_status(ctx)
            sources = status_res["sources"]
            tool_calls.append({"tool": "get_data_sources_status", "result_count": len(sources)})
            if not sources:
                answer = "Ainda não existem fontes sincronizadas (API do Portal Científico ou Excel de docentes)."
            else:
                answer = "Estado atual das fontes de dados carregadas no sistema:" + _format_sources_footer(sources)
        elif plan.intent == "directory_report":
            norm_msg = normalize_text(message_text)
            deg_filter = "D" if ("doutoramento" in norm_msg or "phd" in norm_msg) else None
            cat_filter = (
                "student"
                if ("estudante" in norm_msg and "docente" not in norm_msg)
                else None
            )
            miss_filter: str | None = None
            if "email" in norm_msg and ("sem " in norm_msg or "nao tem" in norm_msg):
                miss_filter = "email"
            elif "scopus" in norm_msg and ("sem " in norm_msg or "nao tem" in norm_msg):
                miss_filter = "scopus_id"
            elif "ciencia" in norm_msg and ("sem " in norm_msg or "nao tem" in norm_msg):
                miss_filter = "ciencia_vitae_id"
            order_dir = "name"
            if "indice h" in norm_msg or "h-index" in norm_msg or "h index" in norm_msg:
                if "scopus" in norm_msg:
                    order_dir = "scopus_h_index"
                elif "wos" in norm_msg:
                    order_dir = "wos_h_index"
                else:
                    order_dir = "scholar_h_index"
            dir_res = query_researchers_directory(
                ctx,
                school_code=plan.school_code,
                category=cat_filter,
                degree_code=deg_filter,
                missing_field=miss_filter,  # type: ignore[arg-type]
                order_by=order_dir,  # type: ignore[arg-type]
                limit=200,
            )
            sources = dir_res["sources"]
            tool_calls.append(
                {
                    "tool": "query_researchers_directory",
                    "school_code": plan.school_code,
                    "degree_code": deg_filter,
                    "missing_field": miss_filter,
                    "total_matching": dir_res["total_matching"],
                }
            )
            summary = dir_res["summary"]
            lines = [
                f"**Total de investigadores correspondentes**: {dir_res['total_matching']}",
                f"- **Por escola**: {', '.join(f'{k}: {v}' for k, v in summary['by_school'].items()) or 'N/D'}",
                f"- **Por categoria**: {', '.join(f'{k}: {v}' for k, v in summary['by_category'].items()) or 'N/D'}",
                f"- **Por grau**: {', '.join(f'{k}: {v}' for k, v in summary['by_degree'].items()) or 'N/D'}",
            ]
            if dir_res.get("researchers"):
                lines.append("")
                lines.append("### Investigadores")
                for item in dir_res["researchers"][:20]:
                    lines.append(
                        f"- **{item['nome']}** ({item.get('escola') or 'N/D'} · {item.get('categoria') or 'N/D'} · grau `{item.get('grau') or 'N/D'}`)"
                    )
            elif dir_res.get("nominal_restricted"):
                lines.append(f"\n*{dir_res['message']}*")
            answer = "\n".join(lines) + _format_sources_footer(sources)
        elif plan.intent == "researcher_report":
            target_researcher_id: UUID | None = None
            target_label: str = ""
            if plan.researcher_query == "__self__":
                target_researcher_id = user.researcher_id
                target_label = user.full_name
                if target_researcher_id is None:
                    answer = "A tua conta ainda não está associada a um registo de docente na intranet."
            else:
                lookup = find_researcher(ctx, plan.researcher_query or "")
                sources = lookup["sources"]
                tool_calls.append(
                    {
                        "tool": "find_researcher",
                        "query": plan.researcher_query,
                        "access_denied": lookup["access_denied"],
                        "matches": len(lookup["matches"]),
                        "hypotheses": len(lookup["hypotheses"]),
                    }
                )
                if lookup["access_denied"]:
                    answer = lookup["message"] + _format_sources_footer(sources)
                elif len(lookup["matches"]) == 1:
                    target_researcher_id = UUID(lookup["matches"][0]["id"])
                    target_label = lookup["matches"][0]["name"]
                elif len(lookup["matches"]) > 1 or len(lookup["hypotheses"]) >= 1:
                    # Regra P0 de integridade: correspondência apenas por nome é sempre
                    # uma hipótese que exige validação (mesmo com 1 único candidato).
                    candidates = lookup["matches"] or lookup["hypotheses"]
                    names_list = "\n".join(
                        f"- {c['name']} ({c.get('school_code') or 'Sem escola'} · CV: `{c.get('ciencia_vitae_id') or 'N/D'}`)"
                        for c in candidates[:5]
                    )
                    plan.needs_clarification = True
                    answer = (
                        "A correspondência apenas pelo nome exige validação antes de gerar relatórios. "
                        "Confirma a identidade indicando o identificador Ciência Vitae ou email institucional:\n"
                        f"{names_list}"
                    )
                else:
                    answer = (
                        f"Não foi encontrado nenhum docente correspondente a `{plan.researcher_query}` "
                        "no âmbito autorizado." + _format_sources_footer(sources)
                    )

            if target_researcher_id is not None:
                data = get_scientific_production_report_data(
                    ctx,
                    researcher_id=target_researcher_id,
                    year_from=plan.year_from,
                    year_to=plan.year_to,
                    compare_years=plan.compare_years,
                    reference_year=reference_year,
                )
                sources = data["sources"]
                tool_calls.append(
                    {
                        "tool": "get_scientific_production_report_data",
                        "scope": data["scope"],
                        "reproducibility_id": data["reproducibility_id"],
                    }
                )
                if data.get("access_denied"):
                    answer = data["message"] + _format_sources_footer(sources)
                else:
                    analytics_summary = {
                        "kpis": data["kpis"],
                        "annual_evolution": data["annual_evolution"],
                        "year_comparison": data["year_comparison"],
                        "reproducibility_id": data["reproducibility_id"],
                    }
                    if plan.wants_reports:
                        report_bundle = self.report_generator.save_report_bundle(
                            data,
                            owner_id=user.id,
                            title=f"Produção Científica — {target_label}",
                            output_dir=self.reports_dir,
                        )
                        tool_calls.append(
                            {
                                "tool": "report_generator",
                                "report_id": report_bundle["report_id"],
                                "report_bundle": report_bundle,
                            }
                        )
                    norm_msg = normalize_text(message_text)
                    answer = self._compose_grounded_answer(
                        heading=f"Produção Científica — {target_label}",
                        data=data,
                        report_bundle=report_bundle,
                        include_publications_list=("lista" in norm_msg or "artigos" in norm_msg),
                    )
        else:
            data = get_scientific_production_report_data(
                ctx,
                school_code=plan.school_code,
                year_from=plan.year_from,
                year_to=plan.year_to,
                researcher_id=plan.researcher_id,
                compare_years=plan.compare_years,
                reference_year=reference_year,
            )
            sources = data["sources"]
            tool_calls.append(
                {
                    "tool": "get_scientific_production_report_data",
                    "scope": data["scope"],
                    "reproducibility_id": data["reproducibility_id"],
                }
            )
            norm_msg = normalize_text(message_text)
            is_ranking_only = _is_individual_ranking_query(norm_msg) and not plan.wants_reports
            is_top_cited_only = _is_top_cited_query(norm_msg) and not plan.wants_reports
            analytics_summary = (
                None
                if (is_ranking_only or is_top_cited_only)
                else {
                    "kpis": data["kpis"],
                    "status_distribution": data["status_distribution"],
                    "annual_evolution": data["annual_evolution"],
                    "top_researchers": data["top_researchers"],
                    "top_students": data["top_students"],
                    "year_comparison": data["year_comparison"],
                    "data_quality": data["data_quality"],
                    "reproducibility_id": data["reproducibility_id"],
                }
            )
            scope_title = (
                f"Produção Científica da {plan.school_code}"
                if plan.school_code
                else "Produção Científica Institucional — ISLA"
            )
            if plan.year_from and plan.year_to:
                scope_title += f" ({plan.year_from}–{plan.year_to})"
            if plan.wants_reports:
                report_bundle = self.report_generator.save_report_bundle(
                    data,
                    owner_id=user.id,
                    title=scope_title,
                    output_dir=self.reports_dir,
                )
                tool_calls.append(
                    {
                        "tool": "report_generator",
                        "report_id": report_bundle["report_id"],
                        "report_bundle": report_bundle,
                    }
                )
            answer = self._compose_grounded_answer(
                heading=scope_title,
                data=data,
                report_bundle=report_bundle,
                ranking_only=is_ranking_only,
                top_cited_only=is_top_cited_only,
            )

        assistant_msg = Message(
            conversation_id=conversation.id,
            role="assistant",
            content=answer,
            sources_json=sources,
            tool_calls_json=tool_calls,
        )
        db.add(assistant_msg)
        db.flush()

        record_audit_log(
            db,
            action="agent.chat.turn",
            resource_type="conversation",
            resource_id=str(conversation.id),
            user_id=user.id,
            user_role=user.role,
            status="success",
            details={
                "intent": plan.intent,
                "needs_clarification": plan.needs_clarification,
                "report_generated": report_bundle is not None,
                "tools_used": [tc["tool"] for tc in tool_calls],
            },
            ip_address=ip_address,
        )
        db.commit()
        db.refresh(assistant_msg)

        return AgentTurnResult(
            conversation_id=conversation.id,
            message_id=assistant_msg.id,
            answer=answer,
            needs_clarification=plan.needs_clarification,
            plan=plan.steps,
            tool_calls=tool_calls,
            sources=sources,
            report_bundle=report_bundle,
            analytics_summary=analytics_summary,
        )

    @staticmethod
    def _compose_grounded_answer(
        *,
        heading: str,
        data: dict[str, Any],
        report_bundle: dict[str, Any] | None,
        ranking_only: bool = False,
        top_cited_only: bool = False,
        include_publications_list: bool = False,
    ) -> str:
        kpis = data["kpis"]
        annual = data["annual_evolution"]
        top_res = data["top_researchers"]
        top_cited = data.get("top_cited_publications") or []
        comparison = data.get("year_comparison")
        quality = data["data_quality"]

        if top_cited_only and top_cited:
            leader = top_cited[0]
            leader_year = f" ({leader['year']})" if leader.get("year") else ""
            lines = [
                f"A publicação com mais citações é **\"{leader['title']}\"**{leader_year}, com **{leader['citations_count']} citações**.",
                "",
                "### Top 5 Publicações Mais Citadas",
            ]
            for idx, p in enumerate(top_cited[:5], start=1):
                yr = f" ({p['year']})" if p.get("year") else ""
                quart = f" · {p['quartile']}" if p.get("quartile") else ""
                raw_authors = p.get("authors")
                if isinstance(raw_authors, str) and raw_authors.strip():
                    authors_str = f" — {raw_authors.strip()}"
                elif isinstance(raw_authors, list):
                    authors_list = [str(a) for a in raw_authors if a]
                    authors_str = f" — {', '.join(authors_list[:3])}" if authors_list else ""
                else:
                    authors_str = ""
                lines.append(
                    f"- **{idx}. {p['title']}**{yr} — **{p['citations_count']} citações**{quart}{authors_str}"
                )
            lines.append(f"\n*ID de reprodutibilidade: `{data['reproducibility_id']}`*")
            return "\n".join(lines)

        if ranking_only and top_res:
            leader = top_res[0]
            leader_school = f" ({leader['school_code']})" if leader.get("school_code") else ""
            lines = [
                f"O investigador com mais publicações é **{leader['name']}**{leader_school}, com **{leader['publications']} publicações** registadas ({leader['citations']} citações).",
                "",
                "### Top 5 Docentes Mais Produtivos",
            ]
            for idx, r in enumerate(top_res[:5], start=1):
                sch = f" ({r['school_code']})" if r.get("school_code") else ""
                lines.append(
                    f"- **{idx}. {r['name']}**{sch} — **{r['publications']} publicações** | Scopus: {r['scopus']} | WoS: {r['wos']} | Q1: {r['q1']} | Citações: {r['citations']}"
                )
            lines.append(f"\n*ID de reprodutibilidade: `{data['reproducibility_id']}`*")
            return "\n".join(lines)

        lines = [
            f"### {heading}",
            f"- **Total de publicações**: {kpis['publications']}",
            f"- **Indexadas Scopus**: {kpis['scopus']} ({kpis['scopus_pct']}%) | **Web of Science**: {kpis['wos']} ({kpis['wos_pct']}%)",
            f"- **Quartis**: Q1={kpis['q1']}, Q2={kpis['q2']}, Q3={kpis['q3']}, Q4={kpis['q4']} (sem quartil: {quality['missing_quartile_count']})",
            f"- **Citações totais**: {kpis['citations']} (média: {kpis['avg_citations']}) | **Open Access**: {kpis['open_access']} ({kpis['open_access_pct']}%)",
        ]

        if annual:
            evo_str = ", ".join(f"{r['year']}: {r['publications']}" for r in annual)
            lines.append(f"- **Evolução anual**: {evo_str}")

        pub_types = data.get("pub_type_distribution") or []
        if pub_types:
            types_str = ", ".join(f"{t['pub_type']}: {t['publications']}" for t in pub_types[:8])
            lines.append(f"- **Tipos de publicação**: {types_str}")

        school_comp = data.get("school_comparison") or []
        if school_comp:
            comp_str = " | ".join(
                f"{s['school_code']}: {s['publications']} pub. (Scopus: {s['scopus']}, WoS: {s['wos']}, Q1+Q2: {s['q1_q2']}, OA: {s['open_access']})"
                for s in school_comp
            )
            lines.append(f"- **Comparação por escola**: {comp_str}")

        if include_publications_list and data.get("publications"):
            lines.append("")
            lines.append("### Lista de Publicações")
            for p in sorted(
                data["publications"],
                key=lambda x: (-(x.get("year") or 0), x.get("title") or ""),
            )[:15]:
                yr = p.get("year") or "S/D"
                venue = p.get("journal_name") or p.get("venue_name") or p.get("pub_type") or "N/D"
                quart = f" · {p['quartile']}" if p.get("quartile") else ""
                lines.append(f"- **({yr}) {p['title']}** — {venue}{quart} ({p.get('citations_count', 0)} cit.)")

        if top_res:
            top_str = ", ".join(
                f"{r['name']} ({r['publications']} pub., {r['citations']} cit.)"
                for r in top_res[:5]
            )
            lines.append(f"- **Docentes mais produtivos**: {top_str}")

        if comparison:
            ya, yb = comparison["year_a"], comparison["year_b"]
            d_pub = comparison["deltas"]["publications"]
            d_cit = comparison["deltas"]["citations"]
            sign_p = "+" if d_pub["delta"] > 0 else ""
            sign_c = "+" if d_cit["delta"] > 0 else ""
            lines.append(
                f"- **Comparação {ya} vs {yb}**: Publicações {d_pub['year_a']} -> {d_pub['year_b']} "
                f"({sign_p}{d_pub['delta']}, {sign_p}{d_pub['delta_pct']}%); "
                f"Citações {d_cit['year_a']} -> {d_cit['year_b']} ({sign_c}{d_cit['delta']})"
            )

        if quality["name_hypotheses_pending_validation"] or quality["missing_quartile_count"]:
            lines.append(
                f"- **Alertas de qualidade**: {quality['missing_quartile_count']} publicações sem quartil; "
                f"{quality['name_hypotheses_pending_validation']} associações por nome pendentes de validação."
            )

        lines.append(f"- **ID de reprodutibilidade**: `{data['reproducibility_id']}`")

        if report_bundle:
            lines.append(
                f"\n**Relatórios gerados**: "
                f"[PDF]({report_bundle['pdf_url']}) | [Excel]({report_bundle['excel_url']})"
            )

        return "\n".join(lines) + _format_sources_footer(data["sources"])
