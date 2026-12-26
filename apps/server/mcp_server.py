"""Servidor MCP local (stdio JSON-RPC 2.0, sin dependencias extra) para MiEstudio.

Permite que asistentes compatibles con MCP busquen clips, consulten estado y creen carruseles.
Uso:
  cd apps/server
  uv run python mcp_server.py
"""
from __future__ import annotations

import json
import sys
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from db import SessionLocal, db_write_lock, init_database
from domain.models import Asset, Job, Project
from pipelines.carousel import STYLE_PRESETS, generate_project_carousel
from pipelines.search_index import hybrid_search

MCP_TOOLS: list[dict[str, Any]] = [
    {
        "name": "search_clips",
        "description": "Busca videos en la biblioteca local de MiEstudio por texto o tema.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "query": {"type": "string", "description": "Texto a buscar (ej. 'café mañana')."},
                "limit": {"type": "integer", "minimum": 1, "maximum": 20, "default": 6},
            },
            "required": ["query"],
        },
    },
    {
        "name": "list_carousels",
        "description": "Lista los carruseles más recientes de MiEstudio.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "limit": {"type": "integer", "minimum": 1, "maximum": 30, "default": 10},
            },
        },
    },
    {
        "name": "create_carousel",
        "description": "Crea y genera un carrusel de 3 a 10 diapositivas usando fotogramas de tu biblioteca.",
        "inputSchema": {
            "type": "object",
            "properties": {
                "idea": {"type": "string", "description": "Tema o idea del carrusel."},
                "brand_kit_id": {"type": "string", "default": "cafe-sol"},
                "format": {"type": "string", "enum": ["4:5", "1:1"], "default": "4:5"},
                "slide_count": {"type": "integer", "minimum": 3, "maximum": 10, "default": 6},
                "style_name": {"type": "string", "default": "Collage de recortes"},
            },
            "required": ["idea"],
        },
    },
    {
        "name": "get_library_summary",
        "description": "Devuelve cuántos clips activos y carruseles tiene tu biblioteca local.",
        "inputSchema": {"type": "object", "properties": {}},
    },
]


def _run_tool(name: str, args: dict[str, Any]) -> dict[str, Any]:
    if name == "search_clips":
        query = str(args.get("query") or "").strip()
        limit = max(1, min(20, int(args.get("limit") or 6)))
        res = hybrid_search(query=query, limit=limit)
        items = [
            {
                "id": a.id,
                "title": a.title or a.original_name,
                "duration": a.duration,
                "width": a.width,
                "height": a.height,
            }
            for a in res["assets"]
            if a.trashed_at is None
        ]
        return {"query": query, "count": len(items), "clips": items}

    if name == "list_carousels":
        limit = max(1, min(30, int(args.get("limit") or 10)))
        with SessionLocal() as session:
            projects = (
                session.execute(
                    select(Project)
                    .options(selectinload(Project.slides))
                    .order_by(Project.created_at.desc())
                    .limit(limit)
                )
                .scalars()
                .all()
            )
            return {
                "carousels": [
                    {
                        "id": p.id,
                        "title": p.title,
                        "status": p.status,
                        "format": p.format,
                        "slidesCount": len(p.slides),
                        "publishedAt": p.published_at.isoformat() if p.published_at else None,
                    }
                    for p in projects
                ]
            }

    if name == "create_carousel":
        idea = str(args.get("idea") or "").strip()
        if len(idea) < 2:
            raise ValueError("La idea debe tener al menos 2 caracteres.")
        brand_kit_id = str(args.get("brand_kit_id") or "cafe-sol")
        fmt = str(args.get("format") or "4:5")
        if fmt not in ("4:5", "1:1"):
            fmt = "4:5"
        slide_count = max(3, min(10, int(args.get("slide_count") or 6)))
        style_name = str(args.get("style_name") or "Collage de recortes")
        if style_name not in STYLE_PRESETS:
            style_name = "Collage de recortes"

        meta = dict(STYLE_PRESETS[style_name])
        meta["requestedSlideCount"] = slide_count
        with db_write_lock:
            with SessionLocal() as session:
                job = Job(type="carousel", status="running", total_items=slide_count)
                session.add(job)
                session.flush()
                proj = Project(
                    job_id=job.id,
                    brand_kit_id=brand_kit_id,
                    title=idea[:80],
                    idea=idea,
                    format=fmt,
                    style_name=style_name,
                    style_json=json.dumps(meta, ensure_ascii=False),
                    status="generating",
                )
                session.add(proj)
                session.commit()
                proj_id = proj.id

        generate_project_carousel(proj_id)
        with SessionLocal() as session:
            fresh = session.execute(
                select(Project).where(Project.id == proj_id).options(selectinload(Project.slides))
            ).scalar_one()
            return {
                "id": fresh.id,
                "status": fresh.status,
                "slidesCount": len(fresh.slides),
                "url": f"http://localhost:3000/studio/{fresh.id}",
            }

    if name == "get_library_summary":
        with SessionLocal() as session:
            active_assets = len(
                session.execute(select(Asset.id).where(Asset.trashed_at.is_(None))).all()
            )
            projects_count = len(session.execute(select(Project.id)).all())
            return {"activeClips": active_assets, "carousels": projects_count}

    raise ValueError(f"Herramienta desconocida: {name}")


def handle_mcp_request(req: dict[str, Any]) -> dict[str, Any] | None:
    req_id = req.get("id")
    method = str(req.get("method") or "")
    params = req.get("params") or {}

    if method == "notifications/initialized" or req_id is None:
        return None

    if method == "initialize":
        return {
            "jsonrpc": "2.0",
            "id": req_id,
            "result": {
                "protocolVersion": "2024-11-05",
                "capabilities": {"tools": {}},
                "serverInfo": {"name": "miestudio-mcp", "version": "1.0.0"},
            },
        }

    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": MCP_TOOLS}}

    if method == "tools/call":
        name = str(params.get("name") or "")
        args = params.get("arguments") or {}
        try:
            data = _run_tool(name, args)
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": json.dumps(data, ensure_ascii=False)}],
                    "isError": False,
                },
            }
        except Exception as exc:  # noqa: BLE001
            return {
                "jsonrpc": "2.0",
                "id": req_id,
                "result": {
                    "content": [{"type": "text", "text": str(exc)}],
                    "isError": True,
                },
            }

    return {
        "jsonrpc": "2.0",
        "id": req_id,
        "error": {"code": -32601, "message": f"Método no soportado: {method}"},
    }


def main() -> None:
    init_database()
    for raw_line in sys.stdin:
        line = raw_line.strip()
        if not line:
            continue
        try:
            req = json.loads(line)
        except json.JSONDecodeError:
            continue
        resp = handle_mcp_request(req)
        if resp is not None:
            sys.stdout.write(json.dumps(resp, ensure_ascii=False) + "\n")
            sys.stdout.flush()


if __name__ == "__main__":
    main()
