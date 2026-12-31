"""
Observabilidade, métricas de produção, alertas (Teams/Webhook) e controlo de custos.
"""

from __future__ import annotations

import json
import logging
import math
import threading
import time
from collections import deque
from datetime import UTC, datetime
from typing import Any

import httpx
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import Settings, get_settings, is_private_or_local_url
from app.models import AuditLog

logger = logging.getLogger("isla.observability")

_LOCK = threading.Lock()
_MAX_SAMPLES = 500
_LATENCIES_MS: deque[float] = deque(maxlen=_MAX_SAMPLES)
_STATS: dict[str, Any] = {
    "total_requests": 0,
    "error_count": 0,
    "fallback_count": 0,
    "blocked_domain_gate": 0,
    "tokens_in_est": 0,
    "tokens_out_est": 0,
    "cost_usd_est": 0.0,
    "started_at": datetime.now(UTC).isoformat(),
}


class JsonLogFormatter(logging.Formatter):
    """Formatter JSON estruturado para agregação de logs em produção."""

    def format(self, record: logging.LogRecord) -> str:
        payload: dict[str, Any] = {
            "ts": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "msg": record.getMessage(),
        }
        if record.exc_info:
            payload["exc"] = self.formatException(record.exc_info)
        return json.dumps(payload, ensure_ascii=False)


def configure_logging(log_format: str = "json") -> None:
    root = logging.getLogger()
    if not root.handlers:
        handler = logging.StreamHandler()
        root.addHandler(handler)
    fmt = JsonLogFormatter() if log_format == "json" else logging.Formatter(
        "%(asctime)s [%(levelname)s] %(name)s: %(message)s"
    )
    for h in root.handlers:
        h.setFormatter(fmt)
    if root.level == logging.NOTSET:
        root.setLevel(logging.INFO)


def estimate_tokens(text: str) -> int:
    if not text:
        return 0
    return max(1, len(text) // 4)


def record_chat_event(
    *,
    latency_ms: float,
    is_error: bool = False,
    is_fallback: bool = False,
    is_domain_blocked: bool = False,
    prompt_chars: int = 0,
    completion_chars: int = 0,
    settings: Settings | None = None,
) -> None:
    cfg = settings or get_settings()
    tin = max(0, prompt_chars // 4)
    tout = max(0, completion_chars // 4)
    # Custo estimado apenas quando o endpoint principal é externo
    is_external = (
        cfg.llm_provider == "openai_compatible"
        and not is_private_or_local_url(cfg.llm_base_url)
    )
    cost = 0.0
    if is_external and (tin or tout):
        cost = (
            (tin / 1_000_000.0) * cfg.llm_cost_input_per_1m_usd
            + (tout / 1_000_000.0) * cfg.llm_cost_output_per_1m_usd
        )

    with _LOCK:
        _STATS["total_requests"] += 1
        if is_error:
            _STATS["error_count"] += 1
        if is_fallback:
            _STATS["fallback_count"] += 1
        if is_domain_blocked:
            _STATS["blocked_domain_gate"] += 1
        _STATS["tokens_in_est"] += tin
        _STATS["tokens_out_est"] += tout
        _STATS["cost_usd_est"] = round(_STATS["cost_usd_est"] + cost, 6)
        _LATENCIES_MS.append(round(latency_ms, 1))


def _percentile(values: list[float], pct: float) -> float:
    if not values:
        return 0.0
    ordered = sorted(values)
    idx = max(0, min(len(ordered) - 1, math.ceil((pct / 100.0) * len(ordered)) - 1))
    return round(ordered[idx], 1)


def check_ollama_health(timeout_seconds: float = 2.0) -> dict[str, Any]:
    url = "http://ollama:11434/api/tags"
    t0 = time.perf_counter()
    try:
        with httpx.Client(timeout=timeout_seconds) as client:
            resp = client.get(url)
            resp.raise_for_status()
            models = [m.get("name") for m in (resp.json().get("models") or [])]
        return {
            "status": "ok",
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
            "models_count": len(models),
        }
    except Exception as exc:
        return {
            "status": "down",
            "latency_ms": round((time.perf_counter() - t0) * 1000, 1),
            "error": str(exc)[:200],
        }


def get_metrics_snapshot(db: Session | None = None, settings: Settings | None = None) -> dict[str, Any]:
    cfg = settings or get_settings()
    with _LOCK:
        total = int(_STATS["total_requests"])
        errors = int(_STATS["error_count"])
        fallbacks = int(_STATS["fallback_count"])
        blocked = int(_STATS["blocked_domain_gate"])
        tin = int(_STATS["tokens_in_est"])
        tout = int(_STATS["tokens_out_est"])
        cost = float(_STATS["cost_usd_est"])
        started_at = _STATS["started_at"]
        latencies = list(_LATENCIES_MS)

    audit_fallbacks_24h = 0
    if db is not None:
        try:
            audit_fallbacks_24h = int(
                db.scalar(
                    select(func.count(AuditLog.id)).where(
                        AuditLog.action == "agent.llm.stream_fallback"
                    )
                )
                or 0
            )
        except Exception:
            audit_fallbacks_24h = 0

    cap = max(float(cfg.llm_monthly_cost_cap_usd), 0.0)
    return {
        "started_at": started_at,
        "llm_provider": cfg.llm_provider,
        "llm_model": cfg.llm_model,
        "external_endpoint": not is_private_or_local_url(cfg.llm_base_url),
        "total_requests": total,
        "error_count": errors,
        "error_rate_pct": round((errors / total) * 100.0, 2) if total else 0.0,
        "fallback_count": fallbacks,
        "fallback_rate_pct": round((fallbacks / total) * 100.0, 2) if total else 0.0,
        "audit_fallbacks_total": audit_fallbacks_24h,
        "domain_gate_blocked": blocked,
        "latency_p50_ms": _percentile(latencies, 50),
        "latency_p95_ms": _percentile(latencies, 95),
        "tokens_in_est": tin,
        "tokens_out_est": tout,
        "cost_usd_est": round(cost, 6),
        "monthly_cost_cap_usd": cap,
        "budget_used_pct": round((cost / cap) * 100.0, 2) if cap > 0 else 0.0,
        "budget_exceeded": cap > 0 and cost >= cap,
        "ollama": check_ollama_health(),
    }


def send_alert(
    title: str,
    message: str,
    *,
    severity: str = "warning",
    details: dict[str, Any] | None = None,
    settings: Settings | None = None,
) -> bool:
    """
    Envia alerta para Microsoft Teams / Slack / Webhook genérico se ALERT_WEBHOOK_URL
    estiver configurado. Fail-safe: nunca propaga exceções para o fluxo principal.
    """
    cfg = settings or get_settings()
    logger.warning("[ALERT:%s] %s — %s | %s", severity.upper(), title, message, details or {})
    webhook = (cfg.alert_webhook_url or "").strip()
    if not webhook:
        return False
    color = "d63638" if severity == "critical" else "f0ad4e"
    payload = {
        "@type": "MessageCard",
        "@context": "http://schema.org/extensions",
        "themeColor": color,
        "summary": title,
        "title": f"[ISLA AI · {severity.upper()}] {title}",
        "text": message,
        "sections": (
            [{"facts": [{"name": k, "value": str(v)} for k, v in details.items()]}]
            if details
            else []
        ),
    }
    try:
        with httpx.Client(timeout=5.0) as client:
            resp = client.post(webhook, json=payload)
            resp.raise_for_status()
        return True
    except Exception as exc:
        logger.warning("Falha ao enviar alerta para webhook: %s", exc)
        return False
