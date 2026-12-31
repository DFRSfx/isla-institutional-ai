from dataclasses import dataclass
from pathlib import Path
from typing import Any
from uuid import UUID

from app.agent.tools import (
    ToolContext,
    find_researcher,
    get_data_sources_status,
    get_scientific_production_report_data,
    query_publications_analytics,
    query_researchers_directory,
    run_readonly_sql,
)
from app.core.permissions import can_view_all_researchers
from app.services.report_generator import ReportGeneratorService
from app.services.semantic_search import EmbeddingClientError, search_publications_semantic

OPENAI_TOOL_SCHEMAS: list[dict[str, Any]] = [
    {
        "type": "function",
        "function": {
            "name": "get_data_sources_status",
            "description": (
                "Consulta a versão, número de registos e data da última atualização das fontes "
                "de dados sincronizadas (API do Portal Científico e Excel de docentes)."
            ),
            "parameters": {"type": "object", "properties": {}, "additionalProperties": False},
        },
    },
    {
        "type": "function",
        "function": {
            "name": "run_readonly_sql",
            "description": (
                "Executa UMA consulta PostgreSQL SELECT só-leitura (com RBAC; apenas admin/direction). "
                "IDEAL para perguntas compostas, comparações entre N investigadores, múltiplas janelas "
                "temporais, rankings com filtros cruzados (escola + citações + Scopus/WoS + Q1) ou "
                "contagens combinadas. Schema permitido:\n"
                "- schools(id, code, name) -- code IN ('EST','ESG')\n"
                "- researchers(id, name, school_id, category, degree_code, ciencia_vitae_id, "
                "scopus_author_id, wos_researcher_id, google_scholar_id, scholar_h_index, scopus_h_index, wos_h_index) "
                "-- SEM coluna is_active! Índices H estão aqui (não existe outra tabela). FK: school_id = schools.id; category IN ('Teacher','Student'); degree_code IN ('D','M','L','N')\n"
                "- publications(id, title, year, pub_type, venue_name, quartile, is_indexed_scopus, is_indexed_wos, "
                "is_open_access, citations_count, is_active) -- Filtrar sempre publications.is_active = true; usar venue_name para revista/conferência\n"
                "- publication_authors(publication_id, researcher_id) "
                "-- FK: publication_id = publications.id AND researcher_id = researchers.id\n"
                "Regras SQL: (1) usar COUNT(DISTINCT r.id) ao contar investigadores com JOINs; "
                "(2) ao procurar por nome, separar primeiro e último nome (ex.: name ILIKE '%Jorge%' AND name ILIKE '%Duque%'); "
                "(3) calcular totais/diferenças diretamente no SQL (não somar de cabeça)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "sql": {
                        "type": "string",
                        "description": "Uma única query PostgreSQL SELECT válida (sem comentários nem ponto e vírgula final múltiplo).",
                    }
                },
                "required": ["sql"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "find_researcher",
            "description": (
                "Pesquisa um docente por Ciência Vitae ID (ex. AAAA-1111-BBBB), email institucional "
                "ou nome. Respeita RBAC no backend. Correspondências apenas por nome devolvem "
                "hipóteses que exigem validação antes de gerar relatórios."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Ciência Vitae ID, email institucional ou nome a pesquisar.",
                    }
                },
                "required": ["query"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "get_scientific_production_report_data",
            "description": (
                "Executa cálculos determinísticos cruzados entre Portal Científico e Excel de docentes "
                "(KPIs, evolução anual, quartis, Scopus/WoS, estado das publicações, docentes/estudantes "
                "mais produtivos, comparação entre dois anos e alertas de qualidade). "
                "Opcionalmente gera os ficheiros PDF e Excel prontos para download."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "school_code": {
                        "type": ["string", "null"],
                        "description": "Código da escola (ex.: 'EST' ou 'ESG'), ou null para âmbito institucional.",
                    },
                    "year_from": {
                        "type": ["integer", "null"],
                        "description": "Ano inicial do intervalo (inclusivo). Deixar null se o utilizador não pediu período específico.",
                    },
                    "year_to": {
                        "type": ["integer", "null"],
                        "description": "Ano final do intervalo (inclusivo). Deixar null se o utilizador não pediu período específico.",
                    },
                    "researcher_id": {
                        "type": ["string", "null"],
                        "description": (
                            "Identificador do docente: nome (ex.: 'Firmino' ou 'Firmino Oliveira da Silva'), "
                            "Ciência Vitae ID (ex.: C21A-91DC-B90B), email institucional ou UUID interno. "
                            "Pode passar o nome diretamente para obter os KPIs e publicações do docente."
                        ),
                    },
                    "compare_year_a": {
                        "type": ["integer", "null"],
                        "description": "Primeiro ano para comparação direta (ex.: 2024).",
                    },
                    "compare_year_b": {
                        "type": ["integer", "null"],
                        "description": "Segundo ano para comparação direta (ex.: 2025).",
                    },
                    "generate_reports": {
                        "type": "boolean",
                        "description": "Se true, gera imediatamente os relatórios PDF e Excel.",
                    },
                    "report_title": {
                        "type": ["string", "null"],
                        "description": "Título opcional para o relatório PDF/Excel.",
                    },
                },
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "search_publications_semantic",
            "description": (
                "Pesquisa semântica (RAG) por tema, tópico científico ou área de investigação "
                "nas publicações do ISLA (ex.: 'quem investiga inteligência artificial na educação', "
                "'artigos sobre cibersegurança', 'publicações sobre sustentabilidade'). "
                "Usar APENAS para descoberta temática; para contagens exatas, KPIs ou relatórios "
                "usar sempre `get_scientific_production_report_data`."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "query": {
                        "type": "string",
                        "description": "Tema, palavras-chave ou frase descritiva do assunto científico a pesquisar.",
                    },
                    "school_code": {
                        "type": ["string", "null"],
                        "description": "Filtro opcional por escola (ex.: 'EST' ou 'ESG').",
                    },
                    "year_from": {
                        "type": ["integer", "null"],
                        "description": "Ano inicial opcional (inclusivo).",
                    },
                    "year_to": {
                        "type": ["integer", "null"],
                        "description": "Ano final opcional (inclusivo).",
                    },
                    "top_k": {
                        "type": "integer",
                        "description": "Número máximo de publicações semelhantes a devolver (1 a 15, padrão 8).",
                    },
                },
                "required": ["query"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_publications_analytics",
            "description": (
                "Consulta analítica flexível em SQL sobre publicações e investigadores com filtros "
                "e agrupamento dinâmico (`group_by`: year, school, quartile, type, journal, researcher, "
                "publication). Ideal para perguntas específicas sem precisar de relatório completo "
                "(ex.: revistas com mais Q1, tipos de publicação, top artigos citados, Open Access por ano)."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "group_by": {
                        "type": "string",
                        "enum": ["year", "school", "quartile", "type", "journal", "researcher", "publication"],
                        "description": "Dimensão de agrupamento ou listagem.",
                    },
                    "order_by": {
                        "type": "string",
                        "enum": ["publications", "citations", "year"],
                        "description": "Critério de ordenação descendente (padrão: publications).",
                    },
                    "school_code": {
                        "type": ["string", "null"],
                        "description": "Filtro opcional por escola ('EST' ou 'ESG').",
                    },
                    "researcher_id": {
                        "type": ["string", "null"],
                        "description": "ID UUID opcional de um docente (obtido via `find_researcher`).",
                    },
                    "year_from": {
                        "type": ["integer", "null"],
                        "description": "Ano inicial opcional (inclusivo).",
                    },
                    "year_to": {
                        "type": ["integer", "null"],
                        "description": "Ano final opcional (inclusivo).",
                    },
                    "quartile": {
                        "type": ["string", "null"],
                        "description": "Filtro opcional por quartil ('Q1', 'Q2', 'Q3', 'Q4').",
                    },
                    "only_scopus": {
                        "type": "boolean",
                        "description": "Se true, filtra apenas publicações indexadas na Scopus.",
                    },
                    "only_wos": {
                        "type": "boolean",
                        "description": "Se true, filtra apenas publicações indexadas na Web of Science.",
                    },
                    "only_open_access": {
                        "type": "boolean",
                        "description": "Se true, filtra apenas publicações em Acesso Aberto.",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Número máximo de resultados (1 a 25, padrão 10).",
                    },
                },
                "required": ["group_by"],
                "additionalProperties": False,
            },
        },
    },
    {
        "type": "function",
        "function": {
            "name": "query_researchers_directory",
            "description": (
                "Consulta o diretório de investigadores do Excel da intranet com filtros por escola, "
                "categoria (Teacher/Student), grau académico (D=Doutoramento, M=Mestrado, L=Licenciatura), "
                "campos em falta (ciencia_vitae_id, scopus_id, wos_id, scholar_id) e ordenação por H-index."
            ),
            "parameters": {
                "type": "object",
                "properties": {
                    "school_code": {
                        "type": ["string", "null"],
                        "description": "Filtro opcional por escola ('EST' ou 'ESG').",
                    },
                    "category": {
                        "type": ["string", "null"],
                        "description": (
                            "Filtro opcional por categoria ('Teacher' ou 'Student'). "
                            "Omitir (null) para incluir todos os investigadores (docentes e estudantes)."
                        ),
                    },
                    "degree_code": {
                        "type": ["string", "null"],
                        "description": (
                            "Filtro opcional por grau académico: usar 'D' para doutoramento/PhD, "
                            "'M' para mestrado, 'L' para licenciatura."
                        ),
                    },
                    "missing_field": {
                        "type": ["string", "null"],
                        "enum": ["ciencia_vitae_id", "scopus_id", "wos_id", "scholar_id", "email", None],
                        "description": "Filtra investigadores a quem falta este identificador ou email.",
                    },
                    "order_by": {
                        "type": "string",
                        "enum": ["name", "scholar_h_index", "scopus_h_index", "wos_h_index"],
                        "description": "Ordenação (padrão: name).",
                    },
                    "limit": {
                        "type": "integer",
                        "description": "Máximo de resultados (1 a 50, padrão 25).",
                    },
                },
                "additionalProperties": False,
            },
        },
    },
]


@dataclass
class ToolExecutionOutput:
    tool_name: str
    llm_payload: dict[str, Any]
    sources: list[dict[str, Any]]
    audit_meta: dict[str, Any]
    analytics_summary: dict[str, Any] | None = None
    report_bundle: dict[str, Any] | None = None


_ADMIN_ORTHOGONAL_TOOLS = frozenset(
    {
        "run_readonly_sql",
        "search_publications_semantic",
        "get_scientific_production_report_data",
        "get_data_sources_status",
    }
)
_USER_SAFE_TOOLS = frozenset(
    {
        "find_researcher",
        "get_scientific_production_report_data",
        "search_publications_semantic",
        "get_data_sources_status",
    }
)


def get_tool_schemas_for_role(role: str) -> list[dict[str, Any]]:
    """
    Expõe apenas 4 ferramentas ortogonais (zero sobreposição) por perfil RBAC:
    - admin/direction: SQL só-leitura + RAG + relatório PDF/Excel + estado das fontes
    - faculty/student: nunca expõe SQL livre (mantém apenas consultas seguras/agregadas)
    """
    allowed = _ADMIN_ORTHOGONAL_TOOLS if can_view_all_researchers(role) else _USER_SAFE_TOOLS
    return [t for t in OPENAI_TOOL_SCHEMAS if t["function"]["name"] in allowed]


def execute_registered_tool(
    *,
    name: str,
    arguments: dict[str, Any],
    ctx: ToolContext,
    report_generator: ReportGeneratorService,
    reports_dir: Path | None = None,
    reference_year: int | None = None,
) -> ToolExecutionOutput:
    """
    Executa uma ferramenta registada respeitando RBAC e minimização de dados enviados ao LLM.
    """
    if name == "get_data_sources_status":
        res = get_data_sources_status(ctx)
        return ToolExecutionOutput(
            tool_name=name,
            llm_payload=res,
            sources=res["sources"],
            audit_meta={"tool": name, "result_count": len(res["sources"])},
        )

    if name == "find_researcher":
        query = str(arguments.get("query") or "")
        res = find_researcher(ctx, query)
        # Regra P0 de integridade: ocultar o UUID em hipóteses apenas por nome para
        # impedir fisicamente que um LLM pequeno avance para relatório sem validação.
        sanitized_hypotheses = [
            {k: v for k, v in h.items() if k != "id"}
            for h in res["hypotheses"]
        ]
        llm_res = {**res, "hypotheses": sanitized_hypotheses}
        if len(res["matches"]) == 1 and not res["access_denied"]:
            llm_res["next_step_hint"] = (
                "Identidade confirmada. Esta ferramenta devolve apenas o perfil do docente "
                "(não contém contagem nem lista de publicações). Chame agora "
                "`query_publications_analytics(group_by='publication', researcher_id=..., include_rows=True)` "
                "para listar artigos/títulos com filtros, ou `get_scientific_production_report_data(researcher_id=...)` "
                "para obter o resumo completo de métricas."
            )
        return ToolExecutionOutput(
            tool_name=name,
            llm_payload=llm_res,
            sources=res["sources"],
            audit_meta={
                "tool": name,
                "query": query,
                "access_denied": res["access_denied"],
                "matches": len(res["matches"]),
                "hypotheses": len(res["hypotheses"]),
                **(
                    {
                        "matched_researcher_id": str(res["matches"][0]["id"]),
                        "matched_researcher_name": res["matches"][0]["name"],
                    }
                    if len(res["matches"]) == 1 and not res["access_denied"]
                    else {}
                ),
            },
        )

    if name == "get_scientific_production_report_data":
        raw_school = arguments.get("school_code")
        school_code: str | None = str(raw_school).strip().upper() if raw_school else None
        if school_code in {"", "ISLA", "ALL", "TODAS", "INSTITUCIONAL", "GLOBAL", "NONE", "NULL"}:
            school_code = None
        year_from = arguments.get("year_from")
        year_to = arguments.get("year_to")
        raw_res_id = arguments.get("researcher_id")
        researcher_uuid: UUID | None = None
        if raw_res_id:
            raw_str = str(raw_res_id).strip()
            try:
                researcher_uuid = UUID(raw_str)
            except ValueError:
                lookup = find_researcher(ctx, raw_str)
                if lookup["access_denied"]:
                    return ToolExecutionOutput(
                        tool_name=name,
                        llm_payload={
                            "access_denied": True,
                            "reason": lookup.get("reason")
                            or "Sem permissão para consultar dados individuais de outros docentes.",
                            "sources": lookup.get("sources", []),
                        },
                        sources=lookup.get("sources", []),
                        audit_meta={"tool": name, "access_denied": True},
                    )
                if len(lookup["matches"]) == 1:
                    researcher_uuid = UUID(lookup["matches"][0]["id"])
                else:
                    return ToolExecutionOutput(
                        tool_name=name,
                        llm_payload={
                            "error": (
                                "Identificador do docente não confirmado ou não encontrado. "
                                "Use o Ciência Vitae ID ou email institucional exato do docente."
                            ),
                            "requires_confirmation": bool(lookup["hypotheses"]),
                            "hypotheses": [
                                {k: v for k, v in h.items() if k != "id"}
                                for h in lookup["hypotheses"]
                            ],
                        },
                        sources=lookup.get("sources", []),
                        audit_meta={"tool": name, "error": "unconfirmed_researcher_identifier"},
                    )

        cy_a = arguments.get("compare_year_a")
        cy_b = arguments.get("compare_year_b")
        compare_years = (
            (min(int(cy_a), int(cy_b)), max(int(cy_a), int(cy_b)))
            if cy_a is not None and cy_b is not None
            else None
        )

        data = get_scientific_production_report_data(
            ctx,
            school_code=str(school_code) if school_code else None,
            year_from=int(year_from) if year_from is not None else None,
            year_to=int(year_to) if year_to is not None else None,
            researcher_id=researcher_uuid,
            compare_years=compare_years,
            reference_year=reference_year,
        )

        if data.get("access_denied"):
            return ToolExecutionOutput(
                tool_name=name,
                llm_payload=data,
                sources=data.get("sources", []),
                audit_meta={"tool": name, "access_denied": True},
            )

        report_bundle: dict[str, Any] | None = None
        if bool(arguments.get("generate_reports")):
            title = str(arguments.get("report_title") or "").strip() or (
                f"Produção Científica da {data['scope']['school_code']}"
                if data["scope"].get("school_code")
                else "Produção Científica Institucional — ISLA"
            )
            report_bundle = report_generator.save_report_bundle(
                data,
                owner_id=ctx.user.id,
                title=title,
                output_dir=reports_dir,
            )

        analytics_summary = {
            "kpis": data["kpis"],
            "status_distribution": data["status_distribution"],
            "annual_evolution": data["annual_evolution"],
            "top_researchers": data["top_researchers"],
            "top_students": data["top_students"],
            "year_comparison": data["year_comparison"],
            "data_quality": data["data_quality"],
            "reproducibility_id": data["reproducibility_id"],
        }

        # Minimização e compactação para o LLM local: apenas métricas agregadas essenciais
        # (reduz drasticamente tokens de contexto, evita truncagem do prompt e acelera inferência;
        # os dados completos mantêm-se intactos em `analytics_summary`, PDF e Excel).
        compact_annual = [
            {
                "year": p.get("year"),
                "pubs": p.get("publications"),
                "indexed": p.get("indexed_scopus_or_wos"),
                "citations": p.get("citations"),
            }
            for p in data["annual_evolution"][-10:]
        ]
        compact_top_researchers = [
            {
                "name": r.get("name"),
                "school": r.get("school_code"),
                "pubs": r.get("publications"),
                "indexed": r.get("indexed_scopus_or_wos"),
                "q1": r.get("q1"),
            }
            for r in data["top_researchers"][:5]
        ]
        compact_top_students = [
            {
                "name": s.get("name"),
                "school": s.get("school_code"),
                "pubs": s.get("publications"),
            }
            for s in data["top_students"][:5]
        ]
        compact_sources = [
            {
                "label": s.get("label"),
                "version": s.get("version"),
                "records": s.get("record_count"),
                "synced_at": str(s.get("synced_at") or "")[:19],
            }
            for s in data["sources"]
        ]
        dq = data["data_quality"]
        compact_quality = {
            k: v
            for k, v in dq.items()
            if (isinstance(v, int) and v > 0) or (k == "notes" and v)
        }
        top_cited_source = data.get("top_cited_publications") or []
        if not top_cited_source and researcher_uuid is not None:
            top_cited_source = sorted(
                [p for p in data.get("publications", []) if int(p.get("citations_count") or 0) > 0],
                key=lambda p: int(p.get("citations_count") or 0),
                reverse=True,
            )[:5]
        compact_top_cited = [
            {
                "title": p.get("title"),
                "year": p.get("year"),
                "citations": p.get("citations_count"),
                "quartile": p.get("quartile"),
                "venue": p.get("venue_name") or p.get("journal_name") or p.get("conference_name"),
                "authors": p.get("authors") or [],
            }
            for p in top_cited_source[:5]
        ]
        minimized_llm_payload = {
            "scope": data["scope"],
            "reproducibility_id": data["reproducibility_id"],
            "kpis": data["kpis"],
            "status_distribution": data["status_distribution"],
            "annual_evolution_recent": compact_annual,
            "quartile_distribution": data["quartile_distribution"],
            "top_researchers": compact_top_researchers,
            "top_students": compact_top_students,
            "top_researchers_restricted": bool(data.get("top_researchers_restricted", False)),
            "top_cited_publications": compact_top_cited,
            "year_comparison": data["year_comparison"],
            "data_quality": compact_quality,
            "sources": compact_sources,
            "report_generated": report_bundle is not None,
        }
        return ToolExecutionOutput(
            tool_name=name,
            llm_payload=minimized_llm_payload,
            sources=data["sources"],
            audit_meta={
                "tool": name,
                "scope": data["scope"],
                "reproducibility_id": data["reproducibility_id"],
                "report_generated": report_bundle is not None,
                "report_bundle": report_bundle,
            },
            analytics_summary=analytics_summary,
            report_bundle=report_bundle,
        )

    if name == "search_publications_semantic":
        query = str(arguments.get("query") or "").strip()
        if not query:
            return ToolExecutionOutput(
                tool_name=name,
                llm_payload={"error": "Parâmetro 'query' obrigatório para pesquisa semântica."},
                sources=[],
                audit_meta={"tool": name, "error": "empty_query"},
            )
        school_code = arguments.get("school_code")
        year_from = arguments.get("year_from")
        year_to = arguments.get("year_to")
        top_k = arguments.get("top_k", 8)
        try:
            res = search_publications_semantic(
                ctx,
                query,
                school_code=str(school_code) if school_code else None,
                year_from=int(year_from) if year_from is not None else None,
                year_to=int(year_to) if year_to is not None else None,
                top_k=int(top_k) if top_k is not None else 8,
            )
        except EmbeddingClientError as exc:
            return ToolExecutionOutput(
                tool_name=name,
                llm_payload={"error": str(exc)},
                sources=[],
                audit_meta={"tool": name, "error": "embedding_error"},
            )
        return ToolExecutionOutput(
            tool_name=name,
            llm_payload=res,
            sources=res.get("sources", []),
            audit_meta={
                "tool": name,
                "query": query,
                "matches": len(res.get("matches", [])),
            },
        )

    if name == "query_publications_analytics":
        group_by = str(arguments.get("group_by") or "publication")
        if group_by not in {"year", "school", "quartile", "type", "journal", "researcher", "publication"}:
            group_by = "publication"
        order_by = str(arguments.get("order_by") or "publications")
        if order_by not in {"publications", "citations", "year"}:
            order_by = "publications"
        school_code = arguments.get("school_code")
        raw_res_id = arguments.get("researcher_id")
        res_uuid: UUID | None = None
        if raw_res_id:
            try:
                res_uuid = UUID(str(raw_res_id))
            except ValueError:
                return ToolExecutionOutput(
                    tool_name=name,
                    llm_payload={"error": f"researcher_id inválido: {raw_res_id}"},
                    sources=[],
                    audit_meta={"tool": name, "error": "invalid_researcher_id"},
                )
        year_from = arguments.get("year_from")
        year_to = arguments.get("year_to")
        quartile = arguments.get("quartile")
        limit = arguments.get("limit", 10)
        res = query_publications_analytics(
            ctx,
            group_by=group_by,  # type: ignore[arg-type]
            order_by=order_by,  # type: ignore[arg-type]
            school_code=str(school_code) if school_code else None,
            year_from=int(year_from) if year_from is not None else None,
            year_to=int(year_to) if year_to is not None else None,
            researcher_id=res_uuid,
            quartile=str(quartile) if quartile else None,
            only_scopus=bool(arguments.get("only_scopus", False)),
            only_wos=bool(arguments.get("only_wos", False)),
            only_open_access=bool(arguments.get("only_open_access", False)),
            limit=int(limit) if limit is not None else 10,
            reference_year=reference_year,
        )
        if res.get("access_denied"):
            return ToolExecutionOutput(
                tool_name=name,
                llm_payload=res,
                sources=res.get("sources", []),
                audit_meta={"tool": name, "access_denied": True, "group_by": group_by},
            )
        return ToolExecutionOutput(
            tool_name=name,
            llm_payload=res,
            sources=res.get("sources", []),
            audit_meta={
                "tool": name,
                "group_by": group_by,
                "order_by": order_by,
                "rows": len(res.get("rows", [])),
                "reproducibility_id": res.get("reproducibility_id"),
            },
        )

    if name == "query_researchers_directory":
        school_code = arguments.get("school_code")
        category = arguments.get("category")
        degree_code = arguments.get("degree_code")
        missing_field = arguments.get("missing_field")
        if missing_field not in {"ciencia_vitae_id", "scopus_id", "wos_id", "scholar_id"}:
            missing_field = None
        order_by = str(arguments.get("order_by") or "name")
        if order_by not in {"name", "scholar_h_index", "scopus_h_index", "wos_h_index"}:
            order_by = "name"
        limit = arguments.get("limit", 25)
        res = query_researchers_directory(
            ctx,
            school_code=str(school_code) if school_code else None,
            category=str(category) if category else None,
            degree_code=str(degree_code) if degree_code else None,
            missing_field=missing_field,  # type: ignore[arg-type]
            order_by=order_by,  # type: ignore[arg-type]
            limit=int(limit) if limit is not None else 25,
        )
        return ToolExecutionOutput(
            tool_name=name,
            llm_payload=res,
            sources=res.get("sources", []),
            audit_meta={
                "tool": name,
                "total_matching": res.get("total_matching", 0),
                "nominal_restricted": res.get("nominal_restricted", False),
            },
        )

    if name == "run_readonly_sql":
        sql_query = str(arguments.get("sql") or "")
        res = run_readonly_sql(ctx, sql_query)
        return ToolExecutionOutput(
            tool_name=name,
            llm_payload=res,
            sources=res.get("sources", []),
            audit_meta={
                "tool": name,
                "row_count": res.get("row_count", 0),
                "access_denied": res.get("access_denied", False),
                "error": res.get("error"),
            },
        )

    return ToolExecutionOutput(
        tool_name=name,
        llm_payload={"error": f"Ferramenta desconhecida: {name}"},
        sources=[],
        audit_meta={"tool": name, "error": "unknown_tool"},
    )
