"""REST endpoints for generating, listing, and deleting unique playlist variations."""

from __future__ import annotations

from fastapi import APIRouter, Depends, File, UploadFile
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.playlist_import import import_playlists_from_json
from app.core.variation_service import (
    delete_project_variations,
    generate_and_persist_variations,
    get_project_or_404,
    list_project_variations,
    update_variation_visual,
)
from app.db.session import get_db_session
from app.schemas.playlist import (
    VariationDeleteResponse,
    VariationGenerateRequest,
    VariationGenerateResponse,
    VariationImportResponse,
    VariationResponse,
    VariationVisualUpdateRequest,
)

router = APIRouter(prefix="/projects", tags=["playlists"])


@router.post(
    "/{project_id}/variations/generate",
    response_model=VariationGenerateResponse,
)
async def generate_variations(
    project_id: str,
    payload: VariationGenerateRequest,
    session: AsyncSession = Depends(get_db_session),
) -> VariationGenerateResponse:
    """Generate a new batch of variations that never repeats an existing order in this project."""
    project = await get_project_or_404(session, project_id)
    return await generate_and_persist_variations(session, project, payload)


@router.post(
    "/{project_id}/variations/import",
    response_model=VariationImportResponse,
)
async def import_variations_json(
    project_id: str,
    file: UploadFile = File(...),
    session: AsyncSession = Depends(get_db_session),
) -> VariationImportResponse:
    """Import curated playlists from JSON by mapping ``brief`` (.md) to scanned ``.mp3`` files."""
    project = await get_project_or_404(session, project_id)
    raw_bytes = await file.read()
    return await import_playlists_from_json(session, project, raw_bytes)


@router.get("/{project_id}/variations", response_model=list[VariationResponse])
async def list_variations(
    project_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> list[VariationResponse]:
    """List every stored variation of a project with its resolved tracklist."""
    project = await get_project_or_404(session, project_id)
    return await list_project_variations(session, project)


@router.patch(
    "/{project_id}/variations/{variation_id}/visual",
    response_model=VariationResponse,
)
async def patch_variation_visual(
    project_id: str,
    variation_id: str,
    payload: VariationVisualUpdateRequest,
    session: AsyncSession = Depends(get_db_session),
) -> VariationResponse:
    """Save or clear per-playlist visual folder and VisualConfig override."""
    project = await get_project_or_404(session, project_id)
    return await update_variation_visual(session, project, variation_id, payload)


@router.delete("/{project_id}/variations", response_model=VariationDeleteResponse)
async def delete_all_variations(
    project_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> VariationDeleteResponse:
    """Delete every variation of a project (frees the whole permutation space)."""
    project = await get_project_or_404(session, project_id)
    return await delete_project_variations(session, project)


@router.delete(
    "/{project_id}/variations/{variation_id}",
    response_model=VariationDeleteResponse,
)
async def delete_variation(
    project_id: str,
    variation_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> VariationDeleteResponse:
    """Delete one specific variation of a project."""
    project = await get_project_or_404(session, project_id)
    return await delete_project_variations(session, project, variation_id=variation_id)
