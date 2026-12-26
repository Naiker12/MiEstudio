from __future__ import annotations

from datetime import datetime, timezone
from uuid import uuid4

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from db import Base


def utcnow() -> datetime:
    return datetime.now(timezone.utc)


def new_id() -> str:
    return uuid4().hex


class Job(Base):
    __tablename__ = "jobs"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    type: Mapped[str] = mapped_column(String(64), nullable=False, default="import")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending")
    progress: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    sequence: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    total_items: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    done_items: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    failed_items: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    payload: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    events: Mapped[list[JobEvent]] = relationship(
        back_populates="job", cascade="all, delete-orphan"
    )
    assets: Mapped[list[Asset]] = relationship(back_populates="job")


class JobEvent(Base):
    __tablename__ = "job_events"
    __table_args__ = (UniqueConstraint("job_id", "seq", name="uq_job_events_job_seq"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    job_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    seq: Mapped[int] = mapped_column(Integer, nullable=False, index=True)
    event_type: Mapped[str] = mapped_column(String(64), nullable=False)
    payload: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    job: Mapped[Job] = relationship(back_populates="events")


class Asset(Base):
    __tablename__ = "assets"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    job_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True, index=True
    )
    original_name: Mapped[str] = mapped_column(String(512), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False, default="video/mp4")
    path: Mapped[str] = mapped_column(Text, nullable=False)
    thumb_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    proxy_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    duration: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    width: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    height: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued", index=True)
    current_step: Mapped[str] = mapped_column(String(64), nullable=False, default="saving")
    progress: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    title: Mapped[str] = mapped_column(String(256), nullable=False, default="")
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    used_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    is_favorite: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    trashed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    job: Mapped[Job | None] = relationship(back_populates="assets")
    scenes: Mapped[list[Scene]] = relationship(
        back_populates="asset", cascade="all, delete-orphan", order_by="Scene.start_s"
    )


class Scene(Base):
    __tablename__ = "scenes"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    asset_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("assets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    scene_index: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    start_s: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    end_s: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    thumb_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    frame_paths: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    phash: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    transcript: Mapped[str] = mapped_column(Text, nullable=False, default="")
    quality_score: Mapped[float | None] = mapped_column(Float, nullable=True)
    best_frame: Mapped[str | None] = mapped_column(Text, nullable=True)
    focus_x: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)
    focus_y: Mapped[float] = mapped_column(Float, nullable=False, default=0.5)

    asset: Mapped[Asset] = relationship(back_populates="scenes")
    scene_tags: Mapped[list[SceneTag]] = relationship(
        back_populates="scene", cascade="all, delete-orphan"
    )


class Tag(Base):
    __tablename__ = "tags"
    __table_args__ = (UniqueConstraint("category", "name", name="uq_tags_category_name"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    category: Mapped[str] = mapped_column(String(32), nullable=False, default="custom")
    name: Mapped[str] = mapped_column(String(128), nullable=False, index=True)

    scene_tags: Mapped[list[SceneTag]] = relationship(
        back_populates="tag", cascade="all, delete-orphan"
    )


class SceneTag(Base):
    __tablename__ = "scene_tags"
    __table_args__ = (UniqueConstraint("scene_id", "tag_id", name="uq_scene_tags_scene_tag"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    scene_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("scenes.id", ondelete="CASCADE"), nullable=False, index=True
    )
    tag_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("tags.id", ondelete="CASCADE"), nullable=False, index=True
    )
    source: Mapped[str] = mapped_column(String(16), nullable=False, default="ai")  # ai | user
    score: Mapped[float] = mapped_column(Float, nullable=False, default=1.0)

    scene: Mapped[Scene] = relationship(back_populates="scene_tags")
    tag: Mapped[Tag] = relationship(back_populates="scene_tags")


class ProcessingStepRecord(Base):
    """Registro de idempotencia: sha256 + step + model_version."""

    __tablename__ = "processing_steps"
    __table_args__ = (
        UniqueConstraint("sha256", "step", "model_version", name="uq_step_idempotency"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    step: Mapped[str] = mapped_column(String(64), nullable=False)
    model_version: Mapped[str] = mapped_column(String(64), nullable=False, default="v1")
    result_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class BrandKit(Base):
    __tablename__ = "brand_kits"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(128), nullable=False, unique=True)
    handle: Mapped[str] = mapped_column(String(64), nullable=False, default="")
    icon_name: Mapped[str] = mapped_column(String(32), nullable=False, default="sun")
    primary_color: Mapped[str] = mapped_column(String(16), nullable=False, default="#dfe600")
    secondary_color: Mapped[str] = mapped_column(String(16), nullable=False, default="#f2c1ea")
    accent_color: Mapped[str] = mapped_column(String(16), nullable=False, default="#ad99d5")
    dark_color: Mapped[str] = mapped_column(String(16), nullable=False, default="#2b2723")
    font_heading: Mapped[str] = mapped_column(String(64), nullable=False, default="Space Mono")
    font_body: Mapped[str] = mapped_column(String(64), nullable=False, default="Outfit")
    tone: Mapped[str] = mapped_column(String(128), nullable=False, default="cercano y creativo")
    forbidden_phrases: Mapped[str] = mapped_column(Text, nullable=False, default="")
    logo_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class Project(Base):
    __tablename__ = "projects"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    job_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True, index=True
    )
    brand_kit_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("brand_kits.id", ondelete="SET NULL"), nullable=True
    )
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    idea: Mapped[str] = mapped_column(Text, nullable=False)
    format: Mapped[str] = mapped_column(String(16), nullable=False, default="4:5")  # 4:5 | 1:1 | 9:16
    template_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    style_name: Mapped[str] = mapped_column(String(128), nullable=False, default="Collage de recortes")
    style_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    caption: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="draft", index=True)
    source_asset_id: Mapped[str | None] = mapped_column(String(64), nullable=True)
    source_id: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    scheduled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    published_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    trashed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True, index=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    slides: Mapped[list[Slide]] = relationship(
        back_populates="project", cascade="all, delete-orphan", order_by="Slide.position"
    )
    brand_kit: Mapped[BrandKit | None] = relationship()


class Slide(Base):
    __tablename__ = "slides"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    project_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    role: Mapped[str] = mapped_column(String(24), nullable=False, default="content")  # cover | content | cta
    label: Mapped[str] = mapped_column(String(64), nullable=False, default="Diapositiva")
    content_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    variants_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    render_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    version_num: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    project: Mapped[Project] = relationship(back_populates="slides")
    versions: Mapped[list[SlideVersion]] = relationship(
        back_populates="slide", cascade="all, delete-orphan", order_by="SlideVersion.version_num.desc()"
    )


class SlideVersion(Base):
    __tablename__ = "slide_versions"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    slide_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("slides.id", ondelete="CASCADE"), nullable=False, index=True
    )
    version_num: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    content_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    instruction: Mapped[str] = mapped_column(Text, nullable=False, default="Versión inicial")
    render_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    slide: Mapped[Slide] = relationship(back_populates="versions")


class Collection(Base):
    __tablename__ = "collections"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    kind: Mapped[str] = mapped_column(String(24), nullable=False, default="manual")  # manual | smart
    rule_tag: Mapped[str | None] = mapped_column(String(128), nullable=True)
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    items: Mapped[list[CollectionItem]] = relationship(
        back_populates="collection", cascade="all, delete-orphan", order_by="CollectionItem.position"
    )


class CollectionItem(Base):
    __tablename__ = "collection_items"
    __table_args__ = (
        UniqueConstraint("collection_id", "asset_id", name="uq_collection_items_col_asset"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    collection_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("collections.id", ondelete="CASCADE"), nullable=False, index=True
    )
    asset_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("assets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    position: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)

    collection: Mapped[Collection] = relationship(back_populates="items")
    asset: Mapped[Asset] = relationship()


class DuplicateGroup(Base):
    __tablename__ = "duplicate_groups"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    signature: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    reason: Mapped[str] = mapped_column(String(32), nullable=False, default="sha256")  # sha256 | phash
    label: Mapped[str] = mapped_column(String(256), nullable=False, default="Tomas repetidas")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="open")  # open | resolved
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )

    items: Mapped[list[DuplicateItem]] = relationship(
        back_populates="group", cascade="all, delete-orphan"
    )


class DuplicateItem(Base):
    __tablename__ = "duplicate_items"
    __table_args__ = (
        UniqueConstraint("group_id", "asset_id", name="uq_duplicate_items_group_asset"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    group_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("duplicate_groups.id", ondelete="CASCADE"), nullable=False, index=True
    )
    asset_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("assets.id", ondelete="CASCADE"), nullable=False, index=True
    )
    decision: Mapped[str] = mapped_column(String(24), nullable=False, default="pending")  # keep | trash | pending
    is_recommended: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)

    group: Mapped[DuplicateGroup] = relationship(back_populates="items")
    asset: Mapped[Asset] = relationship()


class Source(Base):
    """Fuente de entrada para carruseles: texto pegado, enlace web, PDF o nota de voz."""

    __tablename__ = "sources"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    kind: Mapped[str] = mapped_column(String(24), nullable=False, default="text")  # text | url | pdf | voice
    title: Mapped[str] = mapped_column(String(256), nullable=False, default="Fuente")
    origin: Mapped[str] = mapped_column(Text, nullable=False, default="")
    raw_text: Mapped[str] = mapped_column(Text, nullable=False, default="")
    meta_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow, index=True)


class BrandRule(Base):
    """Reglas aprendidas del historial SlideVersion, siempre aprobadas por el usuario antes de usarse."""

    __tablename__ = "brand_rules"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    brand_kit_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("brand_kits.id", ondelete="CASCADE"), nullable=False, index=True
    )
    rule_key: Mapped[str] = mapped_column(String(64), nullable=False, default="custom")
    rule_text: Mapped[str] = mapped_column(Text, nullable=False)
    evidence: Mapped[str] = mapped_column(Text, nullable=False, default="")
    status: Mapped[str] = mapped_column(String(24), nullable=False, default="suggested", index=True)  # suggested | approved | rejected
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), default=utcnow, onupdate=utcnow
    )


class SlideAsset(Base):
    """Relación real entre diapositiva y clip de la biblioteca para 'Usado en N carruseles'."""

    __tablename__ = "slide_assets"

    slide_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("slides.id", ondelete="CASCADE"), primary_key=True
    )
    asset_id: Mapped[str] = mapped_column(
        String(64), ForeignKey("assets.id", ondelete="CASCADE"), primary_key=True, index=True
    )
    start_s: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)


class Attachment(Base):
    """Foto subida por el usuario para repartir entre las diapositivas de una idea."""

    __tablename__ = "attachments"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    project_id: Mapped[str | None] = mapped_column(
        String(64), ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True
    )
    original_name: Mapped[str] = mapped_column(String(512), nullable=False)
    mime_type: Mapped[str] = mapped_column(String(128), nullable=False, default="image/jpeg")
    path: Mapped[str] = mapped_column(Text, nullable=False)
    sha256: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    size: Mapped[int] = mapped_column(Integer, nullable=False, default=0)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)


class DesignTemplate(Base):
    """Plantillas reutilizables de carrusel y estilos extraídos de imágenes de referencia."""

    __tablename__ = "templates"

    id: Mapped[str] = mapped_column(String(64), primary_key=True, default=new_id)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    description: Mapped[str] = mapped_column(Text, nullable=False, default="")
    category: Mapped[str] = mapped_column(String(48), nullable=False, default="completa", index=True)
    format: Mapped[str] = mapped_column(String(16), nullable=False, default="4:5")
    style_name: Mapped[str] = mapped_column(String(128), nullable=False, default="Collage de recortes")
    definition_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    thumbnail_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    is_builtin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), default=utcnow)
