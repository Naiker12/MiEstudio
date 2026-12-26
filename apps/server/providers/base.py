from __future__ import annotations

from typing import Protocol, TypeVar

from pydantic import BaseModel

T = TypeVar("T", bound=BaseModel)


class TextProvider(Protocol):
    async def structured(self, system: str, user: str, schema: type[T]) -> T: ...


class VisionProvider(Protocol):
    async def describe(self, frames: list[bytes], schema: type[T]) -> T: ...


class ImageProvider(Protocol):
    async def generate(self, prompt: str, width: int, height: int) -> bytes: ...


class ClipDescription(BaseModel):
    title: str
    description: str
    activity: list[str]
    subject: list[str]
    place: list[str]
    look: list[str]
    shot_type: list[str]


class Slide(BaseModel):
    role: str  # cover | content | cta
    headline: str
    body: str
    visual_query: str
    layout: str


class CoverVariant(BaseModel):
    angle: str = ""
    headline: str
    body: str


class CarouselPlan(BaseModel):
    style_name: str
    traits: list[str]
    palette: list[str]
    slides: list[Slide]
    caption: str
    cover_variants: list[CoverVariant] = []
