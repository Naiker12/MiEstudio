from __future__ import annotations

import hashlib
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select

from config import get_settings
from db import SessionLocal, db_write_lock
from domain.models import BrandKit
from services.studio.styles import STYLE_PRESETS

router = APIRouter(prefix="/brand-kits", tags=["brand-kits"])

ALLOWED_LOGO_EXTENSIONS = {".png", ".jpg", ".jpeg", ".webp"}
MAX_LOGO_BYTES = 5 * 1024 * 1024  # 5 MB


class BrandKitCreateRequest(BaseModel):
    name: str = Field(..., min_length=1, max_length=128)
    handle: str = Field(default="", max_length=64)
    iconName: str = Field(default="sparkles", max_length=32)
    primaryColor: str = Field(default="#dfe600", pattern="^#[0-9a-fA-F]{6}$")
    secondaryColor: str = Field(default="#f2c1ea", pattern="^#[0-9a-fA-F]{6}$")
    accentColor: str = Field(default="#ad99d5", pattern="^#[0-9a-fA-F]{6}$")
    darkColor: str = Field(default="#2b2723", pattern="^#[0-9a-fA-F]{6}$")
    fontHeading: str = Field(default="Space Mono", max_length=64)
    fontBody: str = Field(default="Outfit", max_length=64)
    tone: str = Field(default="cercano y creativo", max_length=128)
    forbiddenPhrases: str = Field(default="", max_length=500)


class BrandKitUpdateRequest(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=128)
    handle: str | None = Field(default=None, max_length=64)
    iconName: str | None = Field(default=None, max_length=32)
    primaryColor: str | None = Field(default=None, pattern="^#[0-9a-fA-F]{6}$")
    secondaryColor: str | None = Field(default=None, pattern="^#[0-9a-fA-F]{6}$")
    accentColor: str | None = Field(default=None, pattern="^#[0-9a-fA-F]{6}$")
    darkColor: str | None = Field(default=None, pattern="^#[0-9a-fA-F]{6}$")
    fontHeading: str | None = Field(default=None, max_length=64)
    fontBody: str | None = Field(default=None, max_length=64)
    tone: str | None = Field(default=None, max_length=128)
    forbiddenPhrases: str | None = Field(default=None, max_length=500)


def serialize_brand_kit(k: BrandKit) -> dict[str, Any]:
    return {
        "id": k.id,
        "name": k.name,
        "handle": k.handle,
        "iconName": k.icon_name,
        "primaryColor": k.primary_color,
        "secondaryColor": k.secondary_color,
        "accentColor": k.accent_color,
        "darkColor": k.dark_color,
        "fontHeading": k.font_heading,
        "fontBody": k.font_body,
        "tone": k.tone,
        "forbiddenPhrases": k.forbidden_phrases or "",
        "logoUrl": f"/media/brands/{Path(k.logo_path).name}" if k.logo_path else None,
    }


@router.get("")
def list_brand_kits() -> dict[str, Any]:
    with SessionLocal() as session:
        kits = session.execute(select(BrandKit).order_by(BrandKit.created_at.asc())).scalars().all()
        return {
            "items": [serialize_brand_kit(k) for k in kits],
            "styles": list(STYLE_PRESETS.values()),
        }


@router.post("")
def create_brand_kit(body: BrandKitCreateRequest) -> dict[str, Any]:
    name = body.name.strip()
    if not name:
        raise HTTPException(status_code=400, detail="El nombre de la marca es obligatorio.")
    with db_write_lock:
        with SessionLocal() as session:
            existing = session.execute(
                select(BrandKit).where(BrandKit.name == name)
            ).scalar_one_or_none()
            if existing:
                raise HTTPException(status_code=400, detail=f"Ya existe una marca llamada «{name}».")
            kit = BrandKit(
                name=name,
                handle=body.handle.strip(),
                icon_name=body.iconName.strip() or "sparkles",
                primary_color=body.primaryColor.lower(),
                secondary_color=body.secondaryColor.lower(),
                accent_color=body.accentColor.lower(),
                dark_color=body.darkColor.lower(),
                font_heading=body.fontHeading.strip() or "Space Mono",
                font_body=body.fontBody.strip() or "Outfit",
                tone=body.tone.strip() or "cercano y creativo",
                forbidden_phrases=body.forbiddenPhrases.strip(),
            )
            session.add(kit)
            session.commit()
            session.refresh(kit)
            return {**serialize_brand_kit(kit), "message": f"Marca «{kit.name}» creada."}


@router.patch("/{brand_id}")
def update_brand_kit(brand_id: str, body: BrandKitUpdateRequest) -> dict[str, Any]:
    with db_write_lock:
        with SessionLocal() as session:
            kit = session.execute(select(BrandKit).where(BrandKit.id == brand_id)).scalar_one_or_none()
            if not kit:
                raise HTTPException(status_code=404, detail="Marca no encontrada.")
            if body.name is not None:
                clean_name = body.name.strip()
                dupe = session.execute(
                    select(BrandKit).where(BrandKit.name == clean_name, BrandKit.id != brand_id)
                ).scalar_one_or_none()
                if dupe:
                    raise HTTPException(status_code=400, detail=f"Ya existe una marca llamada «{clean_name}».")
                kit.name = clean_name
            if body.handle is not None:
                kit.handle = body.handle.strip()
            if body.iconName is not None:
                kit.icon_name = body.iconName.strip() or "sparkles"
            if body.primaryColor is not None:
                kit.primary_color = body.primaryColor.lower()
            if body.secondaryColor is not None:
                kit.secondary_color = body.secondaryColor.lower()
            if body.accentColor is not None:
                kit.accent_color = body.accentColor.lower()
            if body.darkColor is not None:
                kit.dark_color = body.darkColor.lower()
            if body.fontHeading is not None:
                kit.font_heading = body.fontHeading.strip() or "Space Mono"
            if body.fontBody is not None:
                kit.font_body = body.fontBody.strip() or "Outfit"
            if body.tone is not None:
                kit.tone = body.tone.strip()
            if body.forbiddenPhrases is not None:
                kit.forbidden_phrases = body.forbiddenPhrases.strip()
            session.commit()
            session.refresh(kit)
            return {**serialize_brand_kit(kit), "message": f"Marca «{kit.name}» actualizada."}


@router.delete("/{brand_id}")
def delete_brand_kit(brand_id: str) -> dict[str, Any]:
    with db_write_lock:
        with SessionLocal() as session:
            kit = session.execute(select(BrandKit).where(BrandKit.id == brand_id)).scalar_one_or_none()
            if not kit:
                raise HTTPException(status_code=404, detail="Marca no encontrada.")
            name = kit.name
            session.delete(kit)
            session.commit()
    return {"deleted": True, "id": brand_id, "message": f"Marca «{name}» eliminada."}


@router.post("/{brand_id}/logo")
async def upload_brand_logo(brand_id: str, file: UploadFile = File(...)) -> dict[str, Any]:
    filename = Path(file.filename or "logo.png").name
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_LOGO_EXTENSIONS:
        await file.close()
        raise HTTPException(status_code=400, detail="Usa un logo PNG, JPG o WEBP.")
    data = await file.read(MAX_LOGO_BYTES + 1)
    await file.close()
    if not data or len(data) > MAX_LOGO_BYTES:
        raise HTTPException(status_code=400, detail="El logo debe pesar menos de 5 MB.")

    sha = hashlib.sha256(data).hexdigest()[:16]
    brands_dir = get_settings().data_dir / "brands"
    brands_dir.mkdir(parents=True, exist_ok=True)
    dest = brands_dir / f"{sha}{ext}"
    if not dest.exists():
        dest.write_bytes(data)

    with db_write_lock:
        with SessionLocal() as session:
            kit = session.execute(select(BrandKit).where(BrandKit.id == brand_id)).scalar_one_or_none()
            if not kit:
                raise HTTPException(status_code=404, detail="Marca no encontrada.")
            kit.logo_path = str(dest)
            session.commit()
            session.refresh(kit)
            return {**serialize_brand_kit(kit), "message": "Logo de marca actualizado."}
