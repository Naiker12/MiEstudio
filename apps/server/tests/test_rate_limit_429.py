from __future__ import annotations

import email.message
import io
import json
import urllib.error
from pathlib import Path

import pytest
import yaml
from pydantic import BaseModel

from providers import image as image_mod
from providers import llm as llm_mod
from providers import rate_limit as rl_mod


class _MiniSchema(BaseModel):
    ok: bool


def _make_429(body: dict | None = None, *, retry_after: str | None = None) -> urllib.error.HTTPError:
    hdrs = email.message.Message()
    if retry_after is not None:
        hdrs["Retry-After"] = retry_after
    payload = json.dumps(body or {}).encode("utf-8") if body is not None else b""
    return urllib.error.HTTPError(
        url="https://generativelanguage.googleapis.com/v1beta/models/gemini-3.5-flash-lite:generateContent",
        code=429,
        msg="Too Many Requests",
        hdrs=hdrs,
        fp=io.BytesIO(payload),
    )


def test_parse_gemini_429_per_minute_with_retry_delay() -> None:
    exc = _make_429(
        {
            "error": {
                "code": 429,
                "message": "Quota exceeded.",
                "details": [
                    {
                        "@type": "type.googleapis.com/google.rpc.QuotaFailure",
                        "violations": [
                            {"quotaId": "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"}
                        ],
                    },
                    {
                        "@type": "type.googleapis.com/google.rpc.RetryInfo",
                        "retryDelay": "29.4s",
                    },
                ],
            }
        }
    )
    info = rl_mod.parse_rate_limit_error(exc)
    assert info.scope == "minute"
    assert info.retry_after_s == pytest.approx(29.4)
    assert info.quota_id == "GenerateRequestsPerMinutePerProjectPerModel-FreeTier"

    msg = rl_mod.format_rate_limit_message("Google Gemini", "text", info)
    assert "límite por minuto" in msg
    assert "Texto & Guiones" in msg
    assert "30 s" in msg


def test_parse_gemini_429_per_day_and_retry_after_header() -> None:
    exc_day = _make_429(
        {
            "error": {
                "message": "Daily quota reached",
                "details": [
                    {
                        "@type": "type.googleapis.com/google.rpc.QuotaFailure",
                        "violations": [
                            {"quotaId": "GenerateRequestsPerDayPerProjectPerModel-FreeTier"}
                        ],
                    }
                ],
            }
        }
    )
    info_day = rl_mod.parse_rate_limit_error(exc_day)
    assert info_day.scope == "day"
    msg_day = rl_mod.format_rate_limit_message("Google Gemini", "image", info_day)
    assert "límite diario" in msg_day
    assert "Generación de imágenes" in msg_day

    exc_hdr = _make_429(body=None, retry_after="45")
    info_hdr = rl_mod.parse_rate_limit_error(exc_hdr)
    assert info_hdr.retry_after_s == 45.0


def test_llm_429_cooldown_skips_second_call_until_expiry(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    rl_mod.reset_rate_limits()
    cfg_path = tmp_path / "providers.yaml"
    cfg_path.write_text(
        "profile: hybrid\ncapabilities:\n  text:\n    primary: gemini/gemini-3.5-flash-lite\n",
        encoding="utf-8",
    )
    monkeypatch.setenv("MIESTUDIO_PROVIDERS_CONFIG", str(cfg_path))
    monkeypatch.setenv("GEMINI_API_KEY", "test-key")

    calls = 0

    def fake_call(*_args, **_kwargs):
        nonlocal calls
        calls += 1
        raise _make_429(
            {
                "error": {
                    "details": [
                        {
                            "@type": "type.googleapis.com/google.rpc.QuotaFailure",
                            "violations": [{"quotaId": "RequestsPerMinute"}],
                        },
                        {
                            "@type": "type.googleapis.com/google.rpc.RetryInfo",
                            "retryDelay": "20s",
                        },
                    ]
                }
            }
        )

    monkeypatch.setattr(llm_mod, "_call_single_provider", fake_call)

    parsed1, _src1, err1 = llm_mod.call_structured_json_with_meta(
        "text", "sys", "usr", _MiniSchema
    )
    assert parsed1 is None
    assert calls == 1
    assert err1 is not None and "límite por minuto" in err1 and "Texto & Guiones" in err1

    # Segunda llamada inmediata: NO debe volver a llamar al proveedor mientras dure el cooldown
    parsed2, _src2, err2 = llm_mod.call_structured_json_with_meta(
        "text", "sys", "usr", _MiniSchema
    )
    assert parsed2 is None
    assert calls == 1
    assert err2 is not None and "Pausado" in err2 and "Texto & Guiones" in err2

    rl_mod.reset_rate_limits()


def test_image_429_cooldown_skips_second_call(monkeypatch: pytest.MonkeyPatch) -> None:
    rl_mod.reset_rate_limits()
    monkeypatch.setattr(
        image_mod,
        "image_candidates",
        lambda provider_override=None: [("gemini", "gemini-2.5-flash-image")],
    )
    calls = 0

    class _Fake429Adapter:
        provider_id = "gemini"

        def generate(self, *_args, **_kwargs):
            nonlocal calls
            calls += 1
            raise _make_429(
                {
                    "error": {
                        "details": [
                            {
                                "@type": "type.googleapis.com/google.rpc.QuotaFailure",
                                "violations": [{"quotaId": "ImageGenPerDay-FreeTier"}],
                            }
                        ]
                    }
                }
            )

    monkeypatch.setitem(image_mod.ADAPTERS, "gemini", _Fake429Adapter())

    p1, _s1, err1 = image_mod.generate_image_with_meta("café minimalista")
    assert p1 is None and calls == 1
    assert err1 is not None and "límite diario" in err1 and "Generación de imágenes" in err1

    p2, _s2, err2 = image_mod.generate_image_with_meta("café minimalista")
    assert p2 is None and calls == 1
    assert err2 is not None and "Pausado" in err2 and "Generación de imágenes" in err2

    rl_mod.reset_rate_limits()


def test_config_providers_yaml_updated() -> None:
    cfg_path = Path(__file__).resolve().parents[3] / "config" / "providers.yaml"
    cfg = yaml.safe_load(cfg_path.read_text(encoding="utf-8"))
    caps = cfg["capabilities"]
    assert caps["text"]["primary"] == "gemini/gemini-3.5-flash-lite"
    assert not str(caps["text"].get("fallback", "")).startswith("gemini/")
    assert not str(caps["image"].get("primary", "")).startswith("gemini/")
    assert "gemini-2.5-flash" not in json.dumps(caps)
