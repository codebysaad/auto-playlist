"""Fast Test-Clip Preview generator and local MP4 serving endpoints."""

from __future__ import annotations

import asyncio
import time
import uuid
from pathlib import Path

from fastapi import APIRouter, Depends
from fastapi.responses import FileResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.audio_engine import AudioTrackInput, build_master_audio_wav, get_or_analyze_lufs_cached
from app.core.render_manager import compile_project_compositor
from app.core.render_pipeline import render_plan_with_audio
from app.core.variation_service import get_project_or_404, parse_track_ids
from app.core.variation_visuals import resolve_variation_visuals
from app.core.visual_planner import build_visual_plan
from app.db.models import MediaAsset, PlaylistVariation
from app.db.session import get_db_session
from app.schemas.project import AudioConfig, VisualConfig, VisualMode
from app.schemas.render import PreviewRequest, PreviewResponse

router = APIRouter(tags=["preview"])


@router.post("/projects/{project_id}/preview", response_model=PreviewResponse)
async def generate_preview_clip(
    project_id: str,
    payload: PreviewRequest,
    session: AsyncSession = Depends(get_db_session),
) -> PreviewResponse:
    """Render a lightweight 480p/720p test clip using the real compositor + audio engine."""
    from app.main import AppError

    project = await get_project_or_404(session, project_id)
    variation = await session.get(PlaylistVariation, payload.variation_id)
    if variation is None or variation.project_id != project.id:
        raise AppError("VARIATION_NOT_FOUND", "Variasi tidak ditemukan.", status_code=404)

    audio_cfg = AudioConfig.model_validate_json(project.audio_config_json)
    visual_cfg = VisualConfig.model_validate_json(project.visual_config_json)
    v_mode: VisualMode = "image" if project.visual_mode == "image" else "video"

    assets = list((await session.scalars(select(MediaAsset).where(MediaAsset.project_id == project.id))).all())
    by_id = {a.id: a for a in assets}
    track_ids = parse_track_ids(variation.track_ids_json)

    audio_inputs: list[AudioTrackInput] = []
    for tid in track_ids:
        a = by_id.get(tid)
        if a is None or not Path(a.file_path).is_file():
            raise AppError("AUDIO_FILE_MISSING", "Sebagian file audio variasi hilang di disk.", status_code=400)
        lufs, _ = await get_or_analyze_lufs_cached(
            session, a, audio_cfg.target_lufs, audio_cfg.true_peak_dbtp
        )
        audio_inputs.append(
            AudioTrackInput(a.id, Path(a.file_path), a.file_name, a.file_hash, float(a.duration_sec or 0.0), lufs)
        )

    clip_id = uuid.uuid4().hex[:12]
    preview_dir = settings.temp_dir / "previews"
    preview_dir.mkdir(parents=True, exist_ok=True)
    temp_wav = preview_dir / f"{clip_id}.wav"
    out_mp4 = preview_dir / f"{clip_id}.mp4"

    master = await asyncio.to_thread(
        build_master_audio_wav,
        audio_inputs,
        temp_wav,
        variation.name,
        variation.sequence_hash,
        audio_cfg.target_lufs,
        audio_cfg.true_peak_dbtp,
        audio_cfg.crossfade_sec,
    )

    visual_cfg, visual_inputs, v_mode = await resolve_variation_visuals(
        project, variation, assets
    )
    clip_dur = min(payload.duration_sec, max(1.0, master.total_duration_sec - payload.start_sec))
    out_w, out_h = (854, 480) if payload.resolution == "480p" else (1280, 720)
    if visual_cfg.output_height > visual_cfg.output_width:
        out_w, out_h = (480, 854) if payload.resolution == "480p" else (720, 1280)

    preview_vcfg = visual_cfg.model_copy(update={"output_width": out_w, "output_height": out_h, "fps": 24})
    if not visual_inputs:
        raise AppError("NO_VISUAL_ASSETS", "Variasi atau project belum memiliki aset visual valid.", status_code=400)

    plan = build_visual_plan(
        visual_mode=v_mode,
        assets=visual_inputs,
        config=preview_vcfg,
        target_duration_sec=clip_dur,
        force_continue=True,
    )
    compositor = await compile_project_compositor(session, payload.stack_id or project.active_stack_id)

    try:
        enc_used = await asyncio.to_thread(
            render_plan_with_audio,
            plan,
            master.master_wav_path,
            out_mp4,
            "libx264",
            2,
            visual_cfg.ken_burns_enabled,
            compositor,
            payload.start_sec,
        )
    finally:
        if temp_wav.is_file():
            try:
                temp_wav.unlink()
            except OSError:
                pass

    ts = int(time.time() * 1000)
    return PreviewResponse(
        clip_id=clip_id,
        url=f"/api/v1/preview/file/{clip_id}.mp4?t={ts}",
        duration_sec=round(clip_dur, 2),
        width=out_w,
        height=out_h,
        encoder_used=enc_used,
    )


@router.get("/preview/file/{clip_id}.mp4")
async def serve_preview_clip(clip_id: str) -> FileResponse:
    from app.main import AppError

    if not clip_id.isalnum():
        raise AppError("INVALID_CLIP_ID", "ID preview tidak valid.", status_code=400)
    target = settings.temp_dir / "previews" / f"{clip_id}.mp4"
    if not target.is_file():
        raise AppError("PREVIEW_NOT_FOUND", "File preview tidak ditemukan.", status_code=404)
    return FileResponse(path=str(target), media_type="video/mp4")
