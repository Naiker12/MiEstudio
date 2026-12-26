from __future__ import annotations

from pathlib import Path

import pytest

from providers.llm import candidate_providers_for


def test_privacy_guard_blocks_cloud_vision_frames(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    cfg = tmp_path / "providers.yaml"
    cfg.write_text(
        """profile: hybrid
capabilities:
  vision:
    primary: ollama/qwen3-vl:8b
    fallback: openai/gpt-4o-mini
  text:
    primary: openai/gpt-4o-mini
    fallback: ollama/qwen3:8b
privacy:
  allow_cloud_for_video_frames: false
""",
        encoding="utf-8",
    )
    monkeypatch.setenv("MIESTUDIO_PROVIDERS_CONFIG", str(cfg))

    # Con allow_cloud_for_video_frames=false, los fotogramas NO deben ir a OpenAI
    vision_candidates = candidate_providers_for("vision", allow_frames=True)
    assert vision_candidates == [("ollama", "qwen3-vl:8b")]

    # Texto sin fotogramas sí permite nube en modo híbrido
    text_candidates = candidate_providers_for("text", allow_frames=False)
    assert text_candidates == [("openai", "gpt-4o-mini"), ("ollama", "qwen3:8b")]

    # Ahora habilitar permiso explícito
    cfg.write_text(
        cfg.read_text(encoding="utf-8").replace("false", "true"),
        encoding="utf-8",
    )
    vision_allowed = candidate_providers_for("vision", allow_frames=True)
    assert vision_allowed == [("ollama", "qwen3-vl:8b"), ("openai", "gpt-4o-mini")]
