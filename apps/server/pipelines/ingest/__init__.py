"""Pipeline modular de importación de videos.

Pasos en apps/server/pipelines/ingest/:
- common.py
- media_step.py
- scenes_step.py
- analyze_step.py
- runner.py
"""
from __future__ import annotations

from pipelines.ingest.runner import process_asset

__all__ = ["process_asset"]
