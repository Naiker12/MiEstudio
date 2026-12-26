"""Esquema inicial de MiEstudio (tablas base y tablas virtuales SQLite).

Revision ID: 0001_initial_schema
Revises: None
Create Date: 2026-12-26 11:45:00
"""
from __future__ import annotations

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

from db import VIRTUAL_TABLES_SQL

revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "jobs",
        sa.Column("id", sa.String(64), primary_key=True, nullable=False),
        sa.Column("type", sa.String(64), nullable=False, server_default="import"),
        sa.Column("status", sa.String(32), nullable=False, server_default="pending"),
        sa.Column("progress", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("sequence", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("total_items", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("done_items", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("failed_items", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("payload", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "job_events",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
        sa.Column("job_id", sa.String(64), sa.ForeignKey("jobs.id", ondelete="CASCADE"), nullable=False),
        sa.Column("seq", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(64), nullable=False),
        sa.Column("payload", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("job_id", "seq", name="uq_job_events_job_seq"),
    )
    op.create_index("ix_job_events_job_id", "job_events", ["job_id"])
    op.create_index("ix_job_events_seq", "job_events", ["seq"])

    op.create_table(
        "assets",
        sa.Column("id", sa.String(64), primary_key=True, nullable=False),
        sa.Column("job_id", sa.String(64), sa.ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("original_name", sa.String(512), nullable=False),
        sa.Column("mime_type", sa.String(128), nullable=False, server_default="video/mp4"),
        sa.Column("path", sa.Text(), nullable=False),
        sa.Column("thumb_path", sa.Text(), nullable=True),
        sa.Column("proxy_path", sa.Text(), nullable=True),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("duration", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("width", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("height", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("size", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("status", sa.String(32), nullable=False, server_default="queued"),
        sa.Column("current_step", sa.String(64), nullable=False, server_default="saving"),
        sa.Column("progress", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("title", sa.String(256), nullable=False, server_default=""),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("used_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("is_favorite", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.Column("trashed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_assets_job_id", "assets", ["job_id"])
    op.create_index("ix_assets_sha256", "assets", ["sha256"])
    op.create_index("ix_assets_status", "assets", ["status"])
    op.create_index("ix_assets_trashed_at", "assets", ["trashed_at"])
    op.create_index("ix_assets_created_at", "assets", ["created_at"])

    op.create_table(
        "scenes",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
        sa.Column("asset_id", sa.String(64), sa.ForeignKey("assets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("scene_index", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("start_s", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("end_s", sa.Float(), nullable=False, server_default="0.0"),
        sa.Column("thumb_path", sa.Text(), nullable=True),
        sa.Column("frame_paths", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("phash", sa.String(64), nullable=True),
        sa.Column("transcript", sa.Text(), nullable=False, server_default=""),
        sa.Column("quality_score", sa.Float(), nullable=True),
        sa.Column("best_frame", sa.Text(), nullable=True),
        sa.Column("focus_x", sa.Float(), nullable=False, server_default="0.5"),
        sa.Column("focus_y", sa.Float(), nullable=False, server_default="0.5"),
    )
    op.create_index("ix_scenes_asset_id", "scenes", ["asset_id"])
    op.create_index("ix_scenes_phash", "scenes", ["phash"])

    op.create_table(
        "tags",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
        sa.Column("category", sa.String(32), nullable=False, server_default="custom"),
        sa.Column("name", sa.String(128), nullable=False),
        sa.UniqueConstraint("category", "name", name="uq_tags_category_name"),
    )
    op.create_index("ix_tags_name", "tags", ["name"])

    op.create_table(
        "scene_tags",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
        sa.Column("scene_id", sa.Integer(), sa.ForeignKey("scenes.id", ondelete="CASCADE"), nullable=False),
        sa.Column("tag_id", sa.Integer(), sa.ForeignKey("tags.id", ondelete="CASCADE"), nullable=False),
        sa.Column("source", sa.String(16), nullable=False, server_default="ai"),
        sa.Column("score", sa.Float(), nullable=False, server_default="1.0"),
        sa.UniqueConstraint("scene_id", "tag_id", name="uq_scene_tags_scene_tag"),
    )
    op.create_index("ix_scene_tags_scene_id", "scene_tags", ["scene_id"])
    op.create_index("ix_scene_tags_tag_id", "scene_tags", ["tag_id"])

    op.create_table(
        "processing_steps",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
        sa.Column("sha256", sa.String(64), nullable=False),
        sa.Column("step", sa.String(64), nullable=False),
        sa.Column("model_version", sa.String(64), nullable=False, server_default="v1"),
        sa.Column("result_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("sha256", "step", "model_version", name="uq_step_idempotency"),
    )
    op.create_index("ix_processing_steps_sha256", "processing_steps", ["sha256"])

    op.create_table(
        "brand_kits",
        sa.Column("id", sa.String(64), primary_key=True, nullable=False),
        sa.Column("name", sa.String(128), nullable=False, unique=True),
        sa.Column("handle", sa.String(64), nullable=False, server_default=""),
        sa.Column("icon_name", sa.String(32), nullable=False, server_default="sun"),
        sa.Column("primary_color", sa.String(16), nullable=False, server_default="#dfe600"),
        sa.Column("secondary_color", sa.String(16), nullable=False, server_default="#f2c1ea"),
        sa.Column("accent_color", sa.String(16), nullable=False, server_default="#ad99d5"),
        sa.Column("dark_color", sa.String(16), nullable=False, server_default="#2b2723"),
        sa.Column("font_heading", sa.String(64), nullable=False, server_default="Space Mono"),
        sa.Column("font_body", sa.String(64), nullable=False, server_default="Outfit"),
        sa.Column("tone", sa.String(128), nullable=False, server_default="cercano y creativo"),
        sa.Column("logo_path", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "projects",
        sa.Column("id", sa.String(64), primary_key=True, nullable=False),
        sa.Column("job_id", sa.String(64), sa.ForeignKey("jobs.id", ondelete="SET NULL"), nullable=True),
        sa.Column("brand_kit_id", sa.String(64), sa.ForeignKey("brand_kits.id", ondelete="SET NULL"), nullable=True),
        sa.Column("title", sa.String(256), nullable=False),
        sa.Column("idea", sa.Text(), nullable=False),
        sa.Column("format", sa.String(16), nullable=False, server_default="4:5"),
        sa.Column("style_name", sa.String(128), nullable=False, server_default="Collage de recortes"),
        sa.Column("style_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("caption", sa.Text(), nullable=False, server_default=""),
        sa.Column("status", sa.String(32), nullable=False, server_default="draft"),
        sa.Column("source_asset_id", sa.String(64), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_projects_job_id", "projects", ["job_id"])
    op.create_index("ix_projects_status", "projects", ["status"])
    op.create_index("ix_projects_created_at", "projects", ["created_at"])

    op.create_table(
        "slides",
        sa.Column("id", sa.String(64), primary_key=True, nullable=False),
        sa.Column("project_id", sa.String(64), sa.ForeignKey("projects.id", ondelete="CASCADE"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("role", sa.String(24), nullable=False, server_default="content"),
        sa.Column("label", sa.String(64), nullable=False, server_default="Diapositiva"),
        sa.Column("content_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("variants_json", sa.Text(), nullable=False, server_default="[]"),
        sa.Column("render_path", sa.Text(), nullable=True),
        sa.Column("version_num", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_slides_project_id", "slides", ["project_id"])

    op.create_table(
        "slide_versions",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
        sa.Column("slide_id", sa.String(64), sa.ForeignKey("slides.id", ondelete="CASCADE"), nullable=False),
        sa.Column("version_num", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("content_json", sa.Text(), nullable=False, server_default="{}"),
        sa.Column("instruction", sa.Text(), nullable=False, server_default="Versión inicial"),
        sa.Column("render_path", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_slide_versions_slide_id", "slide_versions", ["slide_id"])

    op.create_table(
        "collections",
        sa.Column("id", sa.String(64), primary_key=True, nullable=False),
        sa.Column("name", sa.String(128), nullable=False),
        sa.Column("kind", sa.String(24), nullable=False, server_default="manual"),
        sa.Column("rule_tag", sa.String(128), nullable=True),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )

    op.create_table(
        "collection_items",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
        sa.Column("collection_id", sa.String(64), sa.ForeignKey("collections.id", ondelete="CASCADE"), nullable=False),
        sa.Column("asset_id", sa.String(64), sa.ForeignKey("assets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.UniqueConstraint("collection_id", "asset_id", name="uq_collection_items_col_asset"),
    )
    op.create_index("ix_collection_items_collection_id", "collection_items", ["collection_id"])
    op.create_index("ix_collection_items_asset_id", "collection_items", ["asset_id"])

    op.create_table(
        "duplicate_groups",
        sa.Column("id", sa.String(64), primary_key=True, nullable=False),
        sa.Column("signature", sa.String(128), nullable=False),
        sa.Column("reason", sa.String(32), nullable=False, server_default="sha256"),
        sa.Column("label", sa.String(256), nullable=False, server_default="Tomas repetidas"),
        sa.Column("status", sa.String(24), nullable=False, server_default="open"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("ix_duplicate_groups_signature", "duplicate_groups", ["signature"], unique=True)

    op.create_table(
        "duplicate_items",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True, nullable=False),
        sa.Column("group_id", sa.String(64), sa.ForeignKey("duplicate_groups.id", ondelete="CASCADE"), nullable=False),
        sa.Column("asset_id", sa.String(64), sa.ForeignKey("assets.id", ondelete="CASCADE"), nullable=False),
        sa.Column("decision", sa.String(24), nullable=False, server_default="pending"),
        sa.Column("is_recommended", sa.Boolean(), nullable=False, server_default=sa.text("0")),
        sa.UniqueConstraint("group_id", "asset_id", name="uq_duplicate_items_group_asset"),
    )
    op.create_index("ix_duplicate_items_group_id", "duplicate_items", ["group_id"])
    op.create_index("ix_duplicate_items_asset_id", "duplicate_items", ["asset_id"])

    for ddl in VIRTUAL_TABLES_SQL:
        op.execute(sa.text(ddl))


def downgrade() -> None:
    op.execute(sa.text("DROP TABLE IF EXISTS scene_fts"))
    op.execute(sa.text("DROP TABLE IF EXISTS scene_vectors"))
    op.drop_table("duplicate_items")
    op.drop_table("duplicate_groups")
    op.drop_table("collection_items")
    op.drop_table("collections")
    op.drop_table("slide_versions")
    op.drop_table("slides")
    op.drop_table("projects")
    op.drop_table("brand_kits")
    op.drop_table("processing_steps")
    op.drop_table("scene_tags")
    op.drop_table("tags")
    op.drop_table("scenes")
    op.drop_table("assets")
    op.drop_table("job_events")
    op.drop_table("jobs")
