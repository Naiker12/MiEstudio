from __future__ import annotations

from typing import Any

from fastapi import APIRouter
from pydantic import BaseModel, Field

from api.assets import asset_to_dict
from pipelines.search_index import hybrid_search
from providers.text import extract_search_chips

router = APIRouter(prefix="/search", tags=["search"])


class SearchRequest(BaseModel):
    query: str = Field(default="", max_length=500)
    chips: list[str] = Field(default_factory=list)
    limit: int = Field(default=24, ge=1, le=60)


class ChipsRequest(BaseModel):
    query: str = Field(..., max_length=500)


@router.post("")
def search_assets(body: SearchRequest) -> dict[str, Any]:
    res = hybrid_search(query=body.query, chips=body.chips, limit=body.limit)
    items = []
    for asset in res["assets"]:
        serialized = asset_to_dict(asset)
        serialized["score"] = res["scores"].get(asset.id, 0.0)
        items.append(serialized)
    return {
        "query": res["query"],
        "searchMode": res["searchMode"],
        "timingMs": res["timingMs"],
        "total": len(items),
        "results": items,
    }


@router.post("/chips")
def search_chips(body: ChipsRequest) -> dict[str, Any]:
    return {
        "query": body.query,
        "chips": extract_search_chips(body.query),
    }
