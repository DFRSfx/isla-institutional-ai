"""
Ferramenta controlada de SQL só-leitura (`run_readonly_sql`) protegida por RBAC.
Permite responder a perguntas compostas/arbitrárias (N investigadores, múltiplas
janelas temporais, filtros cruzados) sem precisar de criar ferramentas à medida.
"""

from __future__ import annotations

import re
from datetime import date, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy import text

from app.agent.tools.context import ToolContext, collect_latest_sources
from app.core.permissions import can_view_all_researchers

ALLOWED_TABLES = frozenset({"schools", "researchers", "publications", "publication_authors"})
FORBIDDEN_KEYWORDS = re.compile(
    r"\b(insert|update|delete|drop|alter|truncate|create|grant|revoke|copy|"
    r"execute|call|do|vacuum|analyze|pg_sleep|pg_read_file|pg_ls_dir|"
    r"information_schema|pg_catalog|users|audit_logs|messages|conversations|"
    r"excel_imports|source_snapshots|email|password_hash|raw_payload)\b",
    re.IGNORECASE,
)
FROM_JOIN_TABLE = re.compile(r"\b(?:from|join)\s+([a-zA-Z_][a-zA-Z0-9_]*)", re.IGNORECASE)
MAX_ROWS = 100


def _validate_readonly_sql(sql: str) -> tuple[str | None, str | None]:
    cleaned = re.sub(r"^\s*```(?:sql)?\s*|\s*```\s*$", "", sql.strip(), flags=re.IGNORECASE)
    cleaned = cleaned.rstrip().rstrip(";").strip()
    if not cleaned:
        return None, "Query SQL vazia."
    # Bloqueia múltiplas instruções (;) e comentários SQL (--, /*)
    if ";" in cleaned or "--" in cleaned or "/*" in cleaned:
        return None, "Apenas uma única instrução SELECT sem comentários é permitida."
    if not re.match(r"^(?:select|with)\b", cleaned, re.IGNORECASE):
        return None, "Apenas instruções SELECT/WITH só-leitura são permitidas."
    bad_kw = FORBIDDEN_KEYWORDS.search(cleaned)
    if bad_kw:
        return None, f"Palavra-chave ou coluna não permitida: {bad_kw.group(0)}."
    cte_names = {
        m.group(1).lower()
        for m in re.finditer(r"(?:\bwith|,)\s*([a-zA-Z_][a-zA-Z0-9_]*)\s+as\s*\(", cleaned, re.IGNORECASE)
    }
    referenced_tables = {m.group(1).lower() for m in FROM_JOIN_TABLE.finditer(cleaned)}
    disallowed = referenced_tables - ALLOWED_TABLES - cte_names
    if disallowed:
        return None, (
            f"Tabela(s) não autorizada(s): {', '.join(sorted(disallowed))}. "
            "Use apenas: schools, researchers (inclui scholar_h_index, scopus_h_index, wos_h_index), "
            "publications (inclui venue_name, is_active), publication_authors."
        )
    return cleaned, None


def _json_safe_value(val: Any) -> Any:
    if isinstance(val, Decimal):
        return int(val) if val == int(val) else float(val)
    if isinstance(val, (datetime, date)):
        return val.isoformat()
    if hasattr(val, "hex"):
        return str(val)
    return val


def run_readonly_sql(ctx: ToolContext, sql: str) -> dict[str, Any]:
    """Executa uma consulta PostgreSQL SELECT só-leitura validada com RBAC."""
    sources = collect_latest_sources(ctx.db)
    if not can_view_all_researchers(ctx.user.role):
        return {
            "access_denied": True,
            "message": (
                "O teu perfil atual não tem permissão para executar consultas SQL nominais. "
                "Apenas utilizadores com perfil de Direção ou Administrador têm acesso."
            ),
            "rows": [],
            "sources": sources,
        }

    cleaned, error = _validate_readonly_sql(sql)
    if error or cleaned is None:
        return {
            "access_denied": False,
            "error": error or "Query inválida.",
            "rows": [],
            "sources": sources,
        }

    try:
        ctx.db.execute(text("SET LOCAL statement_timeout = 5000"))
        result = ctx.db.execute(text(cleaned))
        columns = list(result.keys())
        fetched = result.fetchmany(MAX_ROWS + 1)
        truncated = len(fetched) > MAX_ROWS
        rows = [
            {col: _json_safe_value(val) for col, val in zip(columns, row)}
            for row in fetched[:MAX_ROWS]
        ]
        return {
            "access_denied": False,
            "columns": columns,
            "row_count": len(rows),
            "truncated": truncated,
            "rows": rows,
            "sources": sources,
        }
    except Exception as exc:
        ctx.db.rollback()
        return {
            "access_denied": False,
            "error": (
                f"Erro ao executar SQL: {exc}. "
                "Dica de schema: apenas as tabelas schools, researchers, publications e publication_authors existem; "
                "is_active existe só em publications (nunca em researchers); venue_name guarda revista/conferência; "
                "scholar_h_index, scopus_h_index e wos_h_index estão diretamente em researchers."
            ),
            "rows": [],
            "sources": sources,
        }
