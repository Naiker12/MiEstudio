from __future__ import annotations

import json
import math
import re
import threading
import time
import urllib.error
from dataclasses import dataclass

from providers.registry import CAPABILITY_LABELS

_lock = threading.Lock()


@dataclass(frozen=True)
class RateLimitInfo:
    scope: str  # minute | day | unknown
    retry_after_s: float
    quota_id: str | None = None


@dataclass(frozen=True)
class CooldownEntry:
    expires_at: float
    info: RateLimitInfo
    capability: str


_cooldowns: dict[tuple[str, str], CooldownEntry] = {}


def _parse_delay_seconds(raw: str | None) -> float | None:
    if not raw:
        return None
    s = str(raw).strip().lower()
    if s.endswith("s"):
        try:
            val = float(s[:-1])
            if math.isfinite(val) and val > 0:
                return val
        except ValueError:
            return None
    try:
        val = float(s)
        if math.isfinite(val) and val > 0:
            return val
    except ValueError:
        return None
    return None


def _format_wait(seconds: float) -> str:
    secs = max(1, int(math.ceil(seconds)))
    if secs < 90:
        return f"{secs} s"
    mins = int(math.ceil(secs / 60))
    if mins < 90:
        return f"{mins} min"
    hours = round(secs / 3600, 1)
    return f"{hours:g} h"


def parse_rate_limit_error(exc: urllib.error.HTTPError) -> RateLimitInfo:
    """Extrae retryDelay, quotaId y alcance (minuto/día) de un HTTP 429 (Gemini / OpenAI / genérico)."""
    raw_body = ""
    if hasattr(exc, "_miestudio_body"):
        raw_body = str(getattr(exc, "_miestudio_body"))
    else:
        try:
            raw_body = exc.read().decode("utf-8", errors="replace")
            setattr(exc, "_miestudio_body", raw_body)
        except Exception:
            raw_body = ""

    retry_s: float | None = None
    quota_id: str | None = None
    msg_blob = ""

    if raw_body:
        try:
            parsed = json.loads(raw_body)
            err = parsed.get("error") if isinstance(parsed, dict) else None
            if isinstance(err, dict):
                msg_blob = str(err.get("message") or "")
                details = err.get("details")
                if isinstance(details, list):
                    for detail in details:
                        if not isinstance(detail, dict):
                            continue
                        dtype = str(detail.get("@type") or "")
                        if "RetryInfo" in dtype or "retryDelay" in detail:
                            candidate = _parse_delay_seconds(detail.get("retryDelay"))
                            if candidate is not None:
                                retry_s = candidate
                        if "QuotaFailure" in dtype or "violations" in detail:
                            violations = detail.get("violations")
                            if isinstance(violations, list):
                                for v in violations:
                                    if isinstance(v, dict) and v.get("quotaId"):
                                        quota_id = str(v["quotaId"])
                                        break
        except json.JSONDecodeError:
            msg_blob = raw_body[:300]

    if retry_s is None and exc.headers:
        header_retry = _parse_delay_seconds(exc.headers.get("Retry-After"))
        if header_retry is not None:
            retry_s = header_retry

    if retry_s is None and msg_blob:
        m = re.search(r"retry\s+in\s+([0-9]+(?:\.[0-9]+)?)\s*s", msg_blob, flags=re.IGNORECASE)
        if m:
            retry_s = _parse_delay_seconds(m.group(1))

    combined = f"{quota_id or ''} {msg_blob}".lower()
    if any(k in combined for k in ("perday", "per day", "daily", "rpd")):
        scope = "day"
    elif any(k in combined for k in ("perminute", "per minute", "rpm", "tpm")):
        scope = "minute"
    else:
        scope = "unknown"

    if retry_s is None:
        retry_s = 3600.0 if scope == "day" else 60.0
    retry_s = max(5.0, min(retry_s, 3600.0 if scope != "day" else 86400.0))

    return RateLimitInfo(scope=scope, retry_after_s=retry_s, quota_id=quota_id)


def record_rate_limit(
    provider_id: str,
    model_id: str,
    exc: urllib.error.HTTPError,
    capability: str,
) -> RateLimitInfo:
    info = parse_rate_limit_error(exc)
    entry = CooldownEntry(
        expires_at=time.monotonic() + info.retry_after_s,
        info=info,
        capability=capability,
    )
    with _lock:
        _cooldowns[(provider_id, model_id)] = entry
    return info


def get_active_cooldown(provider_id: str, model_id: str) -> tuple[CooldownEntry, float] | None:
    key = (provider_id, model_id)
    now = time.monotonic()
    with _lock:
        entry = _cooldowns.get(key)
        if not entry:
            return None
        remaining = entry.expires_at - now
        if remaining <= 0:
            _cooldowns.pop(key, None)
            return None
        return entry, remaining


def format_rate_limit_message(
    provider_label: str,
    capability: str,
    info: RateLimitInfo,
    remaining_s: float | None = None,
) -> str:
    cap_label = CAPABILITY_LABELS.get(capability, capability)
    wait_s = remaining_s if remaining_s is not None else info.retry_after_s
    wait_txt = _format_wait(wait_s)
    if info.scope == "day":
        scope_txt = "límite diario"
    elif info.scope == "minute":
        scope_txt = "límite por minuto"
    else:
        scope_txt = "límite de peticiones"
    return (
        f"{provider_label} alcanzó el {scope_txt} en {cap_label}. "
        f"Pausado {wait_txt} antes de volver a intentar"
    )


def reset_rate_limits() -> None:
    with _lock:
        _cooldowns.clear()
