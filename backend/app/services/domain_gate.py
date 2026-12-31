"""
Porteiro semântico local universal (custo $0,00 no OpenRouter).
Usa o modelo local `qwen2.5:7b` (1 token: SIM/NAO) para bloquear QUALQUER pergunta
fora de âmbito (sopa, carros, código, receitas, futebol, cantina, Nobel, etc.)
ANTES de gastar chamadas ou tokens no LLM principal (local ou OpenRouter).
"""

from __future__ import annotations

import logging
import re

import httpx

from app.core.config import Settings, get_settings, is_private_or_local_url

logger = logging.getLogger(__name__)

_GATE_PROMPT = (
    "Classifica se a pergunta pertence ao domínio de produção científica e investigadores de uma instituição de ensino superior "
    "(publicações, artigos, livros, teses, autores, citações, quartis Q1-Q4, Scopus, WoS, acesso aberto, "
    "revistas, conferências, escolas EST/ESG, docentes, estudantes investigadores, graus académicos, índices H, "
    "Google Scholar, Ciência Vitae, relatórios, origem dos dados ou sincronização da base de dados). "
    "Se a pergunta pedir publicações/artigos sobre QUALQUER tema (ex.: turismo, hotelaria, saúde, gestão, IA, cibersegurança, educação), "
    "ou perguntar de onde vieram os dados/última sincronização, responde SIM. "
    "Mesmo que a pergunta não mencione 'ISLA', responde SIM se for sobre estes temas. "
    "Responde NAO apenas para temas alheios (receitas, sopa, lista de compras, carros, código/programação, desporto, "
    "poesia, criptomoedas, horários/cantina, salários, prémios Nobel, meteorologia, história/cultura geral). "
    "Responde APENAS com uma palavra: SIM ou NAO.\n"
    "Exemplos:\n"
    "- 'Quais são 3 publicações sobre turismo sustentável e os autores?' -> SIM\n"
    "- 'De onde vieram os dados da última sincronização?' -> SIM\n"
    "- 'Faz uma lista de compras para o supermercado.' -> NAO\n"
    "- 'Quem foi o primeiro rei de Portugal?' -> NAO"
)

_LOCAL_GATE_MODEL = "qwen2.5:7b"
_LOCAL_OLLAMA_URL = "http://ollama:11434/v1/chat/completions"


def _resolve_local_endpoint(settings: Settings) -> tuple[str, str]:
    """Garante que o porteiro corre sempre localmente a custo zero."""
    if is_private_or_local_url(settings.llm_base_url):
        base = settings.llm_base_url.rstrip("/")
        return f"{base}/chat/completions", settings.llm_model or _LOCAL_GATE_MODEL
    return _LOCAL_OLLAMA_URL, _LOCAL_GATE_MODEL


def check_domain_gate(
    query: str,
    *,
    has_conversation_history: bool = False,
    settings: Settings | None = None,
) -> tuple[bool, float | None]:
    """
    Devolve `(in_domain, confidence_hint)`.
    - Em caso de seguimento curto dentro de conversa ativa (ex.: 'e em 2025?'), permite passar.
    - Fail-open se o Ollama local não responder (nunca parte o chat nem os testes).
    """
    q = (query or "").strip()
    if len(q) < 4:
        return True, None
    if has_conversation_history and len(q.split()) <= 5:
        return True, None

    eff = settings or get_settings()
    url, model = _resolve_local_endpoint(eff)
    # Se o modelo principal for muito pesado (14B/9B), usa sempre o 7B leve só se estiver local via Ollama
    if "14B" in model or "14b" in model or "9B" in model:
        model = _LOCAL_GATE_MODEL

    body = {
        "model": model,
        "messages": [
            {"role": "system", "content": _GATE_PROMPT},
            {"role": "user", "content": f"Pergunta: {q}"},
        ],
        "temperature": 0.0,
        "max_tokens": 3,
        "stream": False,
    }
    try:
        with httpx.Client(timeout=15.0) as client:
            resp = client.post(url, json=body)
            resp.raise_for_status()
            data = resp.json()
        raw = ((data.get("choices") or [{}])[0].get("message") or {}).get("content") or ""
        verdict = re.sub(r"[^A-Z]", "", raw.upper().replace("Ã", "A"))
        if verdict.startswith("NAO") or verdict == "NO":
            return False, -1.0
        if verdict.startswith("SIM") or verdict == "YES":
            return True, 1.0
        return True, None
    except Exception as exc:
        logger.debug("Local domain gate fail-open: %s", exc)
        return True, None
