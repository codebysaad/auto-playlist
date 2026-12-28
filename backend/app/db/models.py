"""SQLAlchemy 2.0 ORM models for Playlist Gen's local SQLite database."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    Float,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import DeclarativeBase, Mapped, mapped_column, relationship


def generate_uuid() -> str:
    """Return a new UUIDv4 string primary key."""
    return str(uuid.uuid4())


def utcnow() -> datetime:
    """Return timezone-aware current UTC timestamp."""
    return datetime.now(UTC)


class Base(DeclarativeBase):
    """Base declarative class for all SQLite ORM tables."""


class EffectStack(Base):
    """Reusable ordered composite stack of visual effects."""

    __tablename__ = "effect_stacks"

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    layers_json: Mapped[str] = mapped_column(Text, nullable=False, default="[]")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    projects: Mapped[list[Project]] = relationship("Project", back_populates="active_stack")


class Project(Base):
    """Persistent workspace project holding media folders and audio/visual configs."""

    __tablename__ = "projects"
    __table_args__ = (
        CheckConstraint("visual_mode IN ('video', 'image')", name="ck_projects_visual_mode"),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    source_dir: Mapped[str] = mapped_column(Text, nullable=False)
    output_dir: Mapped[str] = mapped_column(Text, nullable=False)
    visual_mode: Mapped[str] = mapped_column(String(16), nullable=False, default="video")
    audio_config_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    visual_config_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    active_stack_id: Mapped[str | None] = mapped_column(
        String(36),
        ForeignKey("effect_stacks.id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow, onupdate=utcnow
    )

    active_stack: Mapped[EffectStack | None] = relationship(
        "EffectStack", back_populates="projects"
    )
    media_assets: Mapped[list[MediaAsset]] = relationship(
        "MediaAsset", back_populates="project", cascade="all, delete-orphan"
    )
    variations: Mapped[list[PlaylistVariation]] = relationship(
        "PlaylistVariation", back_populates="project", cascade="all, delete-orphan"
    )
    render_jobs: Mapped[list[RenderJob]] = relationship(
        "RenderJob", back_populates="project", cascade="all, delete-orphan"
    )


class MediaAsset(Base):
    """Scanned local audio, video, or image file metadata and LUFS pass-1 cache."""

    __tablename__ = "media_assets"
    __table_args__ = (
        CheckConstraint(
            "media_type IN ('audio', 'video', 'image')", name="ck_media_assets_media_type"
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    project_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    media_type: Mapped[str] = mapped_column(String(16), nullable=False)
    file_path: Mapped[str] = mapped_column(Text, nullable=False)
    file_name: Mapped[str] = mapped_column(String(512), nullable=False)
    file_hash: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    duration_sec: Mapped[float | None] = mapped_column(Float, nullable=True)
    width: Mapped[int | None] = mapped_column(Integer, nullable=True)
    height: Mapped[int | None] = mapped_column(Integer, nullable=True)
    fps: Mapped[float | None] = mapped_column(Float, nullable=True)
    lufs_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    scanned_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    project: Mapped[Project] = relationship("Project", back_populates="media_assets")


class PlaylistVariation(Base):
    """Unique non-duplicate ordered track sequence generated for a project."""

    __tablename__ = "playlist_variations"
    __table_args__ = (
        UniqueConstraint(
            "project_id", "sequence_hash", name="uq_playlist_variations_project_sequence"
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    project_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    variation_index: Mapped[int] = mapped_column(Integer, nullable=False)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    track_ids_json: Mapped[str] = mapped_column(Text, nullable=False)
    sequence_hash: Mapped[str] = mapped_column(String(64), nullable=False)
    estimated_duration_sec: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    visual_source_dir: Mapped[str | None] = mapped_column(Text, nullable=True)
    visual_config_json: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )

    project: Mapped[Project] = relationship("Project", back_populates="variations")
    render_jobs: Mapped[list[RenderJob]] = relationship(
        "RenderJob", back_populates="variation", cascade="all, delete-orphan"
    )


class EffectPreset(Base):
    """Built-in or user-saved visual effect preset and parameter payload."""

    __tablename__ = "effect_presets"
    __table_args__ = (
        CheckConstraint(
            "trigger_mode IN ('audio_reactive', 'timer')",
            name="ck_effect_presets_trigger_mode",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    name: Mapped[str] = mapped_column(String(255), nullable=False)
    effect_type: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    is_builtin: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    trigger_mode: Mapped[str] = mapped_column(
        String(32), nullable=False, default="audio_reactive"
    )
    params_json: Mapped[str] = mapped_column(Text, nullable=False, default="{}")
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )


class RenderJob(Base):
    """Execution record and telemetry state for single or parallel render jobs."""

    __tablename__ = "render_jobs"
    __table_args__ = (
        CheckConstraint(
            "status IN ('queued', 'preparing', 'rendering', 'completed', "
            "'failed', 'cancelled', 'interrupted')",
            name="ck_render_jobs_status",
        ),
        CheckConstraint(
            "force_fallback_mode IS NULL OR "
            "force_fallback_mode IN ('black_screen', 'freeze_frame')",
            name="ck_render_jobs_fallback_mode",
        ),
    )

    id: Mapped[str] = mapped_column(String(36), primary_key=True, default=generate_uuid)
    project_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("projects.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    variation_id: Mapped[str] = mapped_column(
        String(36),
        ForeignKey("playlist_variations.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="queued")
    progress_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    current_fps: Mapped[float | None] = mapped_column(Float, nullable=True)
    eta_sec: Mapped[float | None] = mapped_column(Float, nullable=True)
    encoder_used: Mapped[str | None] = mapped_column(String(64), nullable=True)
    force_fallback_mode: Mapped[str | None] = mapped_column(String(32), nullable=True)
    output_video_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    output_txt_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    output_json_path: Mapped[str | None] = mapped_column(Text, nullable=True)
    error_message: Mapped[str | None] = mapped_column(Text, nullable=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=utcnow
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    finished_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    project: Mapped[Project] = relationship("Project", back_populates="render_jobs")
    variation: Mapped[PlaylistVariation] = relationship(
        "PlaylistVariation", back_populates="render_jobs"
    )
