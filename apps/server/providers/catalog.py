"""Fachada compatible de catálogo de proveedores.

Los módulos internos viven en:
- providers/registry.py
- providers/classify.py
- providers/connection_test.py
"""
from __future__ import annotations

from providers.classify import classify_model, sort_classified as _sort_classified
from providers.connection_test import _friendly_http_error, _http_get_json, test_provider_connection
from providers.registry import (
    CAPABILITY_LABELS,
    PROVIDERS,
    PROVIDER_BY_ID,
    ProviderSpec,
    mask_secret,
    serialize_provider_catalog,
    upsert_env_var,
)

__all__ = [
    "CAPABILITY_LABELS",
    "PROVIDERS",
    "PROVIDER_BY_ID",
    "ProviderSpec",
    "_friendly_http_error",
    "_http_get_json",
    "_sort_classified",
    "classify_model",
    "mask_secret",
    "serialize_provider_catalog",
    "test_provider_connection",
    "upsert_env_var",
]
