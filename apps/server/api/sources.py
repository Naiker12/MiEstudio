from __future__ import annotations

import json
from pathlib import Path
from typing import Any

from fastapi import APIRouter, File, HTTPException, UploadFile
from pydantic import BaseModel, Field
from sqlalchemy import select

from db import SessionLocal, db_write_lock
from domain.models import Source
from pipelines.sources import (
    MAX_AUDIO_BYTES,
    MAX_PDF_BYTES,
    SourceError,
    extract_text_from_pdf,
    extract_text_from_url,
    normalize_pasted_text,
    transcribe_audio_bytes,
)

router = APIRouter(prefix="/sources", tags=["sources"])

ALLOWED_AUDIO_EXTENSIONS = {".webm", ".wav", ".mp3", ".m4a", ".ogg", ".opus"}


class TextSourceRequest(BaseModel):
    title: str | None = Field(default=None, max_length=160)
    text: str = Field(..., min_length=10, max_length=40_000)


class UrlSourceRequest(BaseModel):
    url: str = Field(..., min_length=8, max_length=1000)


def _serialize_source(src: Source, include_text: bool = False) -> dict[str, Any]:
    try:
        meta = json.loads(src.meta_json or "{}")
    except json.JSONDecodeError:
        meta = {}
    payload: dict[str, Any] = {
        "id": src.id,
        "kind": src.kind,
        "title": src.title,
        "origin": src.origin,
        "charCount": len(src.raw_text or ""),
        "preview": (src.raw_text or "")[:240],
        "meta": meta,
        "createdAt": src.created_at.isoformat() if src.created_at else None,
    }
    if include_text:
        payload["text"] = src.raw_text
    return payload


def _persist_source(kind: str, title: str, origin: str, text: str, meta: dict[str, Any]) -> Source:
    with db_write_lock:
        with SessionLocal() as session:
            src = Source(
                kind=kind,
                title=title[:250],
                origin=origin[:500],
                raw_text=text,
                meta_json=json.dumps(meta, ensure_ascii=False),
            )
            session.add(src)
            session.commit()
            session.refresh(src)
            return src


async def _read_upload_capped(upload: UploadFile, max_bytes: int, label: str) -> bytes:
    chunks: list[bytes] = []
    total = 0
    try:
        while True:
            chunk = await upload.read(65_536)
            if not chunk:
                break
            total += len(chunk)
            if total > max_bytes:
                raise HTTPException(
                    status_code=413,
                    detail=f"El archivo {label} supera el tamaño máximo permitido.",
                )
            chunks.append(chunk)
        return b"".join(chunks)
    finally:
        await upload.close()


@router.get("")
def list_sources() -> dict[str, Any]:
    with SessionLocal() as session:
        rows = (
            session.execute(select(Source).order_by(Source.created_at.desc()).limit(25))
            .scalars()
            .all()
        )
        return {"items": [_serialize_source(r) for r in rows]}


@router.get("/{source_id}")
def get_source(source_id: str) -> dict[str, Any]:
    with SessionLocal() as session:
        src = session.execute(select(Source).where(Source.id == source_id)).scalar_one_or_none()
        if not src:
            raise HTTPException(status_code=404, detail="Fuente no encontrada.")
        return _serialize_source(src, include_text=True)


@router.post("/text")
def create_text_source(body: TextSourceRequest) -> dict[str, Any]:
    try:
        parsed = normalize_pasted_text(body.text, title=body.title)
    except SourceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    src = _persist_source("text", parsed["title"], parsed["origin"], parsed["text"], parsed["meta"])
    return _serialize_source(src, include_text=True)


@router.post("/url")
def create_url_source(body: UrlSourceRequest) -> dict[str, Any]:
    try:
        parsed = extract_text_from_url(body.url)
    except SourceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    src = _persist_source("url", parsed["title"], parsed["origin"], parsed["text"], parsed["meta"])
    return _serialize_source(src, include_text=True)


@router.post("/pdf")
async def create_pdf_source(file: UploadFile = File(...)) -> dict[str, Any]:
    filename = Path(file.filename or "documento.pdf").name
    if Path(filename).suffix.lower() != ".pdf":
        await file.close()
        raise HTTPException(status_code=400, detail="Selecciona un archivo PDF válido (.pdf).")
    data = await _read_upload_capped(file, MAX_PDF_BYTES, "PDF (15 MB)")
    try:
        parsed = extract_text_from_pdf(data, filename)
    except SourceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    src = _persist_source("pdf", parsed["title"], parsed["origin"], parsed["text"], parsed["meta"])
    return _serialize_source(src, include_text=True)


@router.post("/transcribe")
async def create_voice_source(file: UploadFile = File(...)) -> dict[str, Any]:
    filename = Path(file.filename or "nota.webm").name
    ext = Path(filename).suffix.lower()
    if ext not in ALLOWED_AUDIO_EXTENSIONS:
        await file.close()
        raise HTTPException(
            status_code=400,
            detail="Formato de audio no soportado. Usa WEBM, WAV, MP3, M4A, OGG u OPUS.",
        )
    data = await _read_upload_capped(file, MAX_AUDIO_BYTES, "de audio (25 MB)")
    try:
        transcript, engine_used = transcribe_audio_bytes(
            data,
            filename,
            mime_type=file.content_type or "audio/webm",
        )
    except SourceError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    title = transcript[:72].strip() or "Nota de voz"
    src = _persist_source(
        "voice",
        title,
        filename,
        transcript,
        {"engine": engine_used, "chars": len(transcript)},
    )
    out = _serialize_source(src, include_text=True)
    out["engine"] = engine_used
    return out
