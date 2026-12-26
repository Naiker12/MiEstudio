from __future__ import annotations

from typing import Any

from sqlalchemy import select

from db import SessionLocal, db_write_lock
from domain.models import BrandKit

DEFAULT_BRAND_KITS = [
    {
        "id": "cafe-sol",
        "name": "Café Sol",
        "handle": "@cafesol",
        "icon_name": "sun",
        "primary_color": "#dfe600",
        "secondary_color": "#f2c1ea",
        "accent_color": "#ad99d5",
        "dark_color": "#2b2723",
        "font_heading": "Space Mono",
        "font_body": "Outfit",
        "tone": "cálido, cercano y creativo",
    },
    {
        "id": "taller-nube",
        "name": "Taller Nube",
        "handle": "@tallernube",
        "icon_name": "cloud",
        "primary_color": "#dfe600",
        "secondary_color": "#e793cc",
        "accent_color": "#9db4ee",
        "dark_color": "#2b2723",
        "font_heading": "Space Mono",
        "font_body": "Outfit",
        "tone": "práctico, claro y directo",
    },
]

STYLE_PRESETS: dict[str, dict[str, Any]] = {
    "Collage de recortes": {
        "name": "Collage de recortes",
        "traits": ["Textura papel", "Recortes foto", "Stickers", "Bordes rasgados"],
        "palette": ["#dfe600", "#f2c1ea", "#e793cc", "#ad99d5", "#2b2723"],
    },
    "Editorial limpio": {
        "name": "Editorial limpio",
        "traits": ["Tipografía amplia", "Mucho aire", "Marco crema", "Alto contraste"],
        "palette": ["#f7f2ea", "#2b2723", "#dfe600", "#ad99d5", "#ebe6e6"],
    },
    "Bloques pop": {
        "name": "Bloques pop",
        "traits": ["Color intenso", "Tarjetas sólidas", "Lima y rosa", "Ritmo ágil"],
        "palette": ["#dfe600", "#e793cc", "#ad99d5", "#f7f2ea", "#2b2723"],
    },
}


def seed_default_brand_kits() -> None:
    with db_write_lock:
        with SessionLocal() as session:
            for kit in DEFAULT_BRAND_KITS:
                exists = session.execute(
                    select(BrandKit).where(BrandKit.id == kit["id"])
                ).scalar_one_or_none()
                if not exists:
                    session.add(BrandKit(**kit))
            session.commit()
