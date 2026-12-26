from __future__ import annotations

import re
import time
from pathlib import Path
from typing import Any

import sqlite_vec
from sqlalchemy import select, text
from sqlalchemy.orm import selectinload

from db import SessionLocal, db_write_lock
from domain.models import Asset, Scene, SceneTag, Tag
from providers.embed import embed_image, embed_text
from providers.text import strip_accents

RRF_K = 60


def _escape_fts_token(token: str) -> str:
    clean = re.sub(r"[^a-zA-Z0-9áéíóúÁÉÍÓÚñÑüÜ]", "", token)
    return f'"{clean}"*' if clean else ""


def _build_fts_query(raw_query: str) -> str:
    tokens = [t for t in re.split(r"\s+", raw_query.strip()) if t]
    parts = [_escape_fts_token(t) for t in tokens]
    parts = [p for p in parts if p]
    return " OR ".join(parts)


def index_asset_search(asset_id: str, compute_embeddings: bool = True) -> None:
    """Sincroniza `scene_fts` (y opcionalmente `scene_vectors` con SigLIP 2) para un asset."""
    with db_write_lock:
        with SessionLocal() as session:
            stmt = (
                select(Asset)
                .where(Asset.id == asset_id)
                .options(
                    selectinload(Asset.scenes)
                    .selectinload(Scene.scene_tags)
                    .selectinload(SceneTag.tag)
                )
            )
            asset = session.execute(stmt).scalar_one_or_none()
            if not asset:
                return

            all_tags: set[str] = set()
            for scene in asset.scenes:
                for st in scene.scene_tags:
                    all_tags.add(st.tag.name)
            tags_text = " ".join(sorted(all_tags))

            for scene in asset.scenes:
                session.execute(
                    text("DELETE FROM scene_fts WHERE rowid = :rid"),
                    {"rid": scene.id},
                )
                session.execute(
                    text(
                        """
                        INSERT INTO scene_fts (rowid, title, description, tags, transcript)
                        VALUES (:rid, :title, :description, :tags, :transcript)
                        """
                    ),
                    {
                        "rid": scene.id,
                        "title": asset.title or asset.original_name,
                        "description": asset.description or "",
                        "tags": tags_text,
                        "transcript": scene.transcript or "",
                    },
                )
                if compute_embeddings and scene.thumb_path:
                    vec = embed_image(Path(scene.thumb_path))
                    if vec and len(vec) == 768:
                        session.execute(
                            text("DELETE FROM scene_vectors WHERE scene_id = :sid"),
                            {"sid": scene.id},
                        )
                        session.execute(
                            text(
                                "INSERT INTO scene_vectors (scene_id, embedding) VALUES (:sid, :emb)"
                            ),
                            {"sid": scene.id, "emb": sqlite_vec.serialize_float32(vec)},
                        )
            session.commit()


def sync_all_fts_index() -> int:
    """Asegura que los clips importados antes de la Etapa 2 estén indexados en `scene_fts`."""
    with SessionLocal() as session:
        asset_ids = session.execute(select(Asset.id)).scalars().all()
    for aid in asset_ids:
        index_asset_search(aid, compute_embeddings=False)
    return len(asset_ids)


def _has_vectors() -> bool:
    with SessionLocal() as session:
        count = session.execute(text("SELECT COUNT(*) FROM scene_vectors")).scalar_one()
        return int(count or 0) > 0


def hybrid_search(
    query: str,
    chips: list[str] | None = None,
    limit: int = 24,
) -> dict[str, Any]:
    """Combina FTS5 + coincidencia de etiquetas + sqlite-vec (si hay embeddings) vía RRF."""
    started = time.perf_counter()
    raw_query = query.strip()
    active_chips = [c.strip() for c in (chips or []) if c.strip()]
    combined_terms = " ".join([raw_query, *active_chips]).strip()

    vectors_present = _has_vectors()
    query_vec = embed_text(combined_terms) if (vectors_present and combined_terms) else None
    search_mode = "hybrid" if query_vec is not None else "fts+tags"

    # Si no hay consulta ni filtros, devolver los clips más recientes
    if not combined_terms:
        with SessionLocal() as session:
            assets = (
                session.execute(
                    select(Asset)
                    .where(Asset.trashed_at.is_(None))
                    .options(
                        selectinload(Asset.scenes)
                        .selectinload(Scene.scene_tags)
                        .selectinload(SceneTag.tag)
                    )
                    .order_by(Asset.created_at.desc())
                    .limit(limit)
                )
                .scalars()
                .all()
            )
            return {
                "query": raw_query,
                "searchMode": search_mode,
                "assets": assets,
                "scores": {a.id: 1.0 for a in assets},
                "timingMs": round((time.perf_counter() - started) * 1000, 1),
            }

    rrf_scores: dict[str, float] = {}

    def _add_rank(asset_id: str, rank: int, weight: float = 1.0) -> None:
        rrf_scores[asset_id] = rrf_scores.get(asset_id, 0.0) + (weight / (RRF_K + rank))

    with SessionLocal() as session:
        # 1) FTS5 (insensible a acentos: "cafe" encuentra "café")
        fts_q = _build_fts_query(combined_terms)
        if fts_q:
            fts_rows = session.execute(
                text(
                    """
                    SELECT s.asset_id, bm25(scene_fts) AS rank_score
                    FROM scene_fts
                    JOIN scenes s ON s.id = scene_fts.rowid
                    WHERE scene_fts MATCH :q
                    ORDER BY rank_score
                    LIMIT 60
                    """
                ),
                {"q": fts_q},
            ).fetchall()
            seen_fts: set[str] = set()
            rank_i = 1
            for row in fts_rows:
                aid = row[0]
                if aid not in seen_fts:
                    seen_fts.add(aid)
                    _add_rank(aid, rank_i, weight=1.15)
                    rank_i += 1

        # 2) Coincidencia por etiquetas y nombre/título (subcadena sin acentos)
        term_norms = [
            strip_accents(t).lower()
            for t in re.split(r"\s+", combined_terms)
            if len(t.strip()) >= 2
        ]
        all_assets = (
            session.execute(
                select(Asset)
                .where(Asset.trashed_at.is_(None))
                .options(
                    selectinload(Asset.scenes)
                    .selectinload(Scene.scene_tags)
                    .selectinload(SceneTag.tag)
                )
            )
            .scalars()
            .all()
        )
        tag_matches: list[tuple[int, str]] = []
        for asset in all_assets:
            haystack = strip_accents(
                " ".join(
                    [
                        asset.title or "",
                        asset.description or "",
                        asset.original_name or "",
                        *(st.tag.name for s in asset.scenes for st in s.scene_tags),
                    ]
                )
            ).lower()
            hits = sum(1 for tn in term_norms if tn in haystack)
            if hits > 0:
                tag_matches.append((hits, asset.id))
        tag_matches.sort(key=lambda pair: (-pair[0], pair[1]))
        for rank_i, (_hits, aid) in enumerate(tag_matches[:60], start=1):
            _add_rank(aid, rank_i, weight=1.0)

        # 3) Vectores SigLIP 2 en sqlite-vec (si hay embeddings reales indexados)
        if query_vec is not None:
            vec_rows = session.execute(
                text(
                    """
                    SELECT s.asset_id, v.distance
                    FROM scene_vectors v
                    JOIN scenes s ON s.id = v.scene_id
                    WHERE v.embedding MATCH :vec AND k = 40
                    ORDER BY v.distance
                    """
                ),
                {"vec": sqlite_vec.serialize_float32(query_vec)},
            ).fetchall()
            seen_vec: set[str] = set()
            rank_i = 1
            for row in vec_rows:
                aid = row[0]
                if aid not in seen_vec:
                    seen_vec.add(aid)
                    _add_rank(aid, rank_i, weight=1.35)
                    rank_i += 1

        ranked_ids = [
            aid
            for aid, _score in sorted(rrf_scores.items(), key=lambda kv: kv[1], reverse=True)[
                :limit
            ]
        ]
        by_id = {a.id: a for a in all_assets}
        ordered_assets = [by_id[aid] for aid in ranked_ids if aid in by_id]

    return {
        "query": raw_query,
        "searchMode": search_mode,
        "assets": ordered_assets,
        "scores": {a.id: round(rrf_scores[a.id], 5) for a in ordered_assets},
        "timingMs": round((time.perf_counter() - started) * 1000, 1),
    }


def _phash_distance(h1: str | None, h2: str | None) -> int | None:
    if not h1 or not h2:
        return None
    try:
        return bin(int(h1, 16) ^ int(h2, 16)).count("1")
    except ValueError:
        return None


def find_similar_assets(asset_id: str, limit: int = 8) -> tuple[list[Asset], str]:
    """Devuelve clips parecidos usando vectores si existen; si no, etiquetas + pHash + orientación."""
    with SessionLocal() as session:
        all_assets = (
            session.execute(
                select(Asset)
                .where(Asset.trashed_at.is_(None))
                .options(
                    selectinload(Asset.scenes)
                    .selectinload(Scene.scene_tags)
                    .selectinload(SceneTag.tag)
                )
            )
            .scalars()
            .all()
        )
        target = next((a for a in all_assets if a.id == asset_id), None)
        if not target:
            return [], "none"

        target_tags = {
            st.tag.name.lower() for s in target.scenes for st in s.scene_tags
        }
        target_phash = target.scenes[0].phash if target.scenes else None
        target_portrait = (target.height or 0) > (target.width or 0)

        scored: list[tuple[float, Asset]] = []
        for other in all_assets:
            if other.id == asset_id:
                continue
            other_tags = {
                st.tag.name.lower() for s in other.scenes for st in s.scene_tags
            }
            overlap = len(target_tags & other_tags)
            union = max(1, len(target_tags | other_tags))
            score = (overlap / union) * 2.0

            other_portrait = (other.height or 0) > (other.width or 0)
            if other_portrait == target_portrait:
                score += 0.35

            other_phash = other.scenes[0].phash if other.scenes else None
            dist = _phash_distance(target_phash, other_phash)
            if dist is not None:
                score += max(0.0, (64 - dist) / 64.0)

            scored.append((score, other))

        scored.sort(key=lambda pair: (-pair[0], pair[1].id))
        return [asset for _score, asset in scored[:limit]], "tags+phash"
