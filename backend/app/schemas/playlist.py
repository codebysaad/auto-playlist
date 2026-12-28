"""Pydantic v2 DTO schemas for playlist variation generation, listing, and deletion."""

from __future__ import annotations

from datetime import datetime
from typing import Literal

from pydantic import BaseModel, Field

from app.schemas.project import VisualConfig

GenerationSamplingMode = Literal["sparse", "dense", "mixed"]


class VariationGenerateRequest(BaseModel):
    """Input for generating a new batch of unique playlist variations."""

    songs_per_playlist: int = Field(..., ge=1, le=500)
    variation_count: int = Field(..., ge=1, le=5000)
    seed: int | None = Field(default=None, ge=0, description="Optional deterministic RNG seed")


class VariationTrackItem(BaseModel):
    """One ordered track slot inside a playlist variation."""

    position: int = Field(..., ge=1)
    asset_id: str
    file_name: str | None = None
    duration_sec: float | None = None
    is_missing: bool = Field(..., description="True if the audio asset no longer exists in the project")


class VariationResponse(BaseModel):
    """Persisted unique playlist variation with resolved tracklist."""

    id: str
    project_id: str
    variation_index: int
    name: str
    songs_count: int
    sequence_hash: str
    estimated_duration_sec: float
    has_missing_tracks: bool
    visual_source_dir: str | None = None
    visual_config: VisualConfig | None = None
    tracks: list[VariationTrackItem] = Field(default_factory=list)
    created_at: datetime


class VariationGenerateResponse(BaseModel):
    """Result of a generation batch including permutation capacity accounting."""

    project_id: str
    songs_per_playlist: int
    requested_count: int
    generated_count: int
    sampling_mode: GenerationSamplingMode
    total_capacity: int
    existing_count_before: int
    remaining_capacity_after: int
    variations: list[VariationResponse] = Field(default_factory=list)


class VariationDeleteResponse(BaseModel):
    """Confirmation payload after deleting one or all variations of a project."""

    project_id: str
    deleted_ids: list[str] = Field(default_factory=list)
    deleted_count: int = 0


class ImportedPlaylistMissingTrack(BaseModel):
    """Tracks referenced in an imported playlist JSON that were not found in scanned audio."""

    playlist_name: str
    brief: str
    expected_file_name: str
    title: str | None = None


class VariationVisualUpdateRequest(BaseModel):
    """Per-playlist visual folder and configuration override payload."""

    visual_source_dir: str | None = None
    visual_config: VisualConfig | None = None


class VariationImportResponse(BaseModel):
    """Summary returned after importing curated playlists from a JSON file."""

    project_id: str
    imported_count: int
    skipped_duplicate_count: int
    skipped_empty_count: int
    missing_tracks: list[ImportedPlaylistMissingTrack] = Field(default_factory=list)
    variations: list[VariationResponse] = Field(default_factory=list)
