from __future__ import annotations

import json
from typing import Any

from sqlalchemy import select
from sqlalchemy.orm import selectinload

from db import SessionLocal, db_write_lock
from domain.models import BrandRule, Project, Slide, SlideVersion, utcnow


def analyze_brand_corrections(brand_kit_id: str) -> list[BrandRule]:
    """Compara SlideVersion inicial (v1) vs última versión en proyectos de la marca.

    Solo propone reglas como 'suggested'; nunca las aplica hasta que el usuario las apruebe.
    """
    with SessionLocal() as session:
        projects = (
            session.execute(
                select(Project)
                .where(Project.brand_kit_id == brand_kit_id)
                .options(selectinload(Project.slides).selectinload(Slide.versions))
            )
            .scalars()
            .all()
        )
        existing_rules = (
            session.execute(
                select(BrandRule).where(BrandRule.brand_kit_id == brand_kit_id)
            )
            .scalars()
            .all()
        )

    existing_keys = {r.rule_key for r in existing_rules}

    compared = 0
    old_lens: list[int] = []
    new_lens: list[int] = []
    excl_removed = 0
    excl_added = 0
    cover_decapitalized = 0
    stickers_off = 0
    tape_off = 0
    to_centered = 0
    to_collage = 0

    for project in projects:
        for slide in project.slides:
            versions = sorted(slide.versions, key=lambda v: v.version_num)
            if len(versions) < 2:
                continue
            try:
                v_first = json.loads(versions[0].content_json or "{}")
                v_last = json.loads(versions[-1].content_json or "{}")
            except json.JSONDecodeError:
                continue
            if v_first == v_last:
                continue

            compared += 1
            h1 = str(v_first.get("headline") or "").strip()
            h2 = str(v_last.get("headline") or "").strip()
            if h1 and h2 and h1 != h2:
                old_lens.append(len(h1))
                new_lens.append(len(h2))
                if "!" in h1 and "!" not in h2:
                    excl_removed += 1
                elif "!" not in h1 and "!" in h2:
                    excl_added += 1
                if slide.role == "cover" and h1.isupper() and not h2.isupper():
                    cover_decapitalized += 1

            b1 = str(v_first.get("body") or "").strip()
            b2 = str(v_last.get("body") or "").strip()
            if b1 and b2 and b1 != b2:
                if "!" in b1 and "!" not in b2:
                    excl_removed += 1
                elif "!" not in b1 and "!" in b2:
                    excl_added += 1

            if v_first.get("show_stickers", True) and not v_last.get("show_stickers", True):
                stickers_off += 1
            if v_first.get("show_tape", True) and not v_last.get("show_tape", True):
                tape_off += 1
            if v_first.get("layout") != v_last.get("layout"):
                if v_last.get("layout") == "centered":
                    to_centered += 1
                elif v_last.get("layout") == "collage":
                    to_collage += 1

    candidates: list[tuple[str, str, str]] = []
    if old_lens and new_lens:
        avg_old = sum(old_lens) / len(old_lens)
        avg_new = sum(new_lens) / len(new_lens)
        if avg_old - avg_new >= 6 and avg_new <= avg_old * 0.85:
            candidates.append(
                (
                    "shorter_headlines",
                    f"Usar títulos más cortos (alrededor de {max(18, int(round(avg_new)))} caracteres).",
                    f"Acortaste {len(new_lens)} titular(es): promedio bajó de {round(avg_old)} a {round(avg_new)} caracteres.",
                )
            )
    if excl_removed >= 1 and excl_added == 0:
        candidates.append(
            (
                "no_exclamation",
                "Evitar signos de exclamación en titulares y textos.",
                f"Quitaste signos de exclamación en {excl_removed} edición(es).",
            )
        )
    if cover_decapitalized >= 1:
        candidates.append(
            (
                "sentence_case_cover",
                "Escribir portadas en formato oración en lugar de TODO MAYÚSCULAS.",
                f"Cambiaste {cover_decapitalized} portada(s) de mayúsculas a minúsculas/oración.",
            )
        )
    if stickers_off >= 1:
        candidates.append(
            (
                "no_stickers",
                "Generar diapositivas limpias sin stickers decorativos.",
                f"Desactivaste stickers en {stickers_off} diapositiva(s).",
            )
        )
    if tape_off >= 1:
        candidates.append(
            (
                "no_tape",
                "No añadir cinta adhesiva sobre las fotos.",
                f"Quitaste la cinta en {tape_off} diapositiva(s).",
            )
        )
    if to_centered >= 2 and to_centered > to_collage:
        candidates.append(
            (
                "prefer_centered",
                "Preferir diseño centrado en las diapositivas de contenido.",
                f"Centraste {to_centered} diapositiva(s).",
            )
        )
    elif to_collage >= 2 and to_collage > to_centered:
        candidates.append(
            (
                "prefer_collage",
                "Preferir alineación a la izquierda (estilo collage).",
                f"Moviste {to_collage} diapositiva(s) a la izquierda.",
            )
        )

    created: list[BrandRule] = []
    if candidates:
        with db_write_lock:
            with SessionLocal() as session:
                for key, text, evidence in candidates:
                    if key in existing_keys:
                        continue
                    rule = BrandRule(
                        brand_kit_id=brand_kit_id,
                        rule_key=key,
                        rule_text=text,
                        evidence=evidence,
                        status="suggested",
                    )
                    session.add(rule)
                    session.flush()
                    created.append(rule)
                session.commit()
    return created


def list_brand_rules(brand_kit_id: str) -> list[BrandRule]:
    with SessionLocal() as session:
        return list(
            session.execute(
                select(BrandRule)
                .where(BrandRule.brand_kit_id == brand_kit_id)
                .order_by(BrandRule.created_at.desc())
            )
            .scalars()
            .all()
        )


def get_approved_brand_rules(brand_kit_id: str | None) -> list[BrandRule]:
    if not brand_kit_id:
        return []
    with SessionLocal() as session:
        return list(
            session.execute(
                select(BrandRule).where(
                    BrandRule.brand_kit_id == brand_kit_id,
                    BrandRule.status == "approved",
                )
            )
            .scalars()
            .all()
        )


def apply_deterministic_brand_rules(
    specs: list[dict[str, Any]], rules: list[BrandRule]
) -> list[dict[str, Any]]:
    keys = {r.rule_key for r in rules}
    if not keys:
        return specs
    out: list[dict[str, Any]] = []
    for spec in specs:
        item = dict(spec)
        if "no_exclamation" in keys:
            item["headline"] = str(item.get("headline") or "").replace("¡", "").replace("!", "").strip()
            item["body"] = str(item.get("body") or "").replace("¡", "").replace("!", "").strip()
        if "sentence_case_cover" in keys and item.get("role") == "cover":
            h = str(item.get("headline") or "").strip()
            if h.isupper() and len(h) > 1:
                item["headline"] = h[:1].upper() + h[1:].lower()
        if "no_stickers" in keys:
            item["show_stickers"] = False
        if "no_tape" in keys:
            item["show_tape"] = False
        if "prefer_centered" in keys and item.get("role") == "content":
            item["layout"] = "centered"
        elif "prefer_collage" in keys and item.get("role") == "content":
            item["layout"] = "collage"
        out.append(item)
    return out


def serialize_brand_rule(rule: BrandRule) -> dict[str, Any]:
    return {
        "id": rule.id,
        "brandKitId": rule.brand_kit_id,
        "ruleKey": rule.rule_key,
        "ruleText": rule.rule_text,
        "evidence": rule.evidence,
        "status": rule.status,
        "createdAt": rule.created_at.isoformat() if rule.created_at else None,
        "updatedAt": rule.updated_at.isoformat() if rule.updated_at else None,
    }


def update_brand_rule_status(brand_kit_id: str, rule_id: str, status: str) -> BrandRule | None:
    with db_write_lock:
        with SessionLocal() as session:
            rule = session.execute(
                select(BrandRule).where(
                    BrandRule.id == rule_id, BrandRule.brand_kit_id == brand_kit_id
                )
            ).scalar_one_or_none()
            if not rule:
                return None
            rule.status = status
            rule.updated_at = utcnow()
            session.commit()
            session.refresh(rule)
            return rule
