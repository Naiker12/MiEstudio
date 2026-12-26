from __future__ import annotations

from typing import Any

from fastapi import APIRouter

from services.deletion import empty_trash, list_trash_items

router = APIRouter(prefix="/trash", tags=["trash"])


@router.get("")
def get_trash() -> dict[str, Any]:
    return list_trash_items()


@router.delete("")
def clear_trash() -> dict[str, Any]:
    return empty_trash()
