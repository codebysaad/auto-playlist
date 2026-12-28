"""Render validation, parallel queue control (start/cancel/retry), and SSE event stream."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator
from datetime import UTC, datetime

from fastapi import APIRouter, Depends, Query
from fastapi.responses import StreamingResponse
from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.render_manager import _serialize_job, render_manager
from app.core.variation_service import get_project_or_404
from app.core.variation_visuals import resolve_variation_visuals
from app.core.visual_planner import build_visual_plan
from app.db.models import MediaAsset, PlaylistVariation, RenderJob
from app.db.session import get_db_session
from app.schemas.project import VisualConfig, VisualMode
from app.schemas.render import (
    RenderJobResponse,
    RenderStartRequest,
    RenderValidateIssue,
    RenderValidateRequest,
    RenderValidateResponse,
)

router = APIRouter(tags=["render"])


async def _validate_variations_for_render(
    session: AsyncSession,
    project_id: str,
    variation_ids: list[str],
) -> RenderValidateResponse:
    project = await get_project_or_404(session, project_id)
    assets = list((await session.scalars(select(MediaAsset).where(MediaAsset.project_id == project.id))).all())

    issues: list[RenderValidateIssue] = []
    for vid in variation_ids:
        variation = await session.get(PlaylistVariation, vid)
        if variation is None or variation.project_id != project.id:
            continue
        visual_cfg, visual_inputs, v_mode = await resolve_variation_visuals(
            project, variation, assets
        )
        if not visual_inputs:
            return RenderValidateResponse(
                ok=False,
                error_code="NO_VISUAL_ASSETS",
                message=f"Variasi '{variation.name}' belum memiliki aset {v_mode} valid.",
                issues=[],
            )
        plan = build_visual_plan(
            visual_mode=v_mode,
            assets=visual_inputs,
            config=visual_cfg,
            target_duration_sec=float(variation.estimated_duration_sec),
            force_continue=False,
        )
        if plan.needs_fallback:
            issues.append(
                RenderValidateIssue(
                    variation_id=variation.id,
                    variation_name=variation.name,
                    error_code="VISUAL_SHORTER_THAN_AUDIO",
                    message=(
                        f"Durasi visual ({plan.cycle_duration_sec:.1f}s) lebih pendek dari audio "
                        f"({plan.target_duration_sec:.1f}s) saat Looping OFF (kurang {plan.shortfall_sec:.1f}s)."
                    ),
                    audio_duration_sec=plan.target_duration_sec,
                    visual_cycle_duration_sec=plan.cycle_duration_sec,
                    shortfall_sec=plan.shortfall_sec,
                )
            )

    if issues:
        return RenderValidateResponse(
            ok=False,
            error_code="VISUAL_SHORTER_THAN_AUDIO",
            message=f"{len(issues)} variasi memiliki durasi visual lebih pendek dari audio.",
            issues=issues,
        )
    return RenderValidateResponse(ok=True, message="Seluruh variasi siap dirender.", issues=[])


from pathlib import Path  # noqa: E402


@router.post("/render/validate", response_model=RenderValidateResponse)
async def validate_render(
    payload: RenderValidateRequest,
    session: AsyncSession = Depends(get_db_session),
) -> RenderValidateResponse:
    """Validate visual vs audio duration before enqueueing render jobs (F-09)."""
    return await _validate_variations_for_render(session, payload.project_id, payload.variation_ids)


@router.post("/render/start", response_model=list[RenderJobResponse])
async def start_render(
    payload: RenderStartRequest,
    session: AsyncSession = Depends(get_db_session),
) -> list[RenderJobResponse]:
    """Enqueue 1 or more variations into the parallel render worker pool."""
    from app.main import AppError

    project = await get_project_or_404(session, payload.project_id)
    if not payload.force_continue:
        validation = await _validate_variations_for_render(
            session, project.id, payload.variation_ids
        )
        if not validation.ok:
            raise AppError(
                error_code=validation.error_code or "RENDER_VALIDATION_FAILED",
                message=validation.message,
                status_code=409,
                details={"issues": [i.model_dump() for i in validation.issues]},
            )

    created_jobs: list[tuple[RenderJob, str]] = []
    for vid in payload.variation_ids:
        variation = await session.get(PlaylistVariation, vid)
        if variation is None or variation.project_id != project.id:
            continue
        job = RenderJob(
            project_id=project.id,
            variation_id=variation.id,
            status="queued",
            progress_pct=0.0,
            force_fallback_mode=payload.fallback_mode if payload.force_continue else None,
        )
        session.add(job)
        created_jobs.append((job, variation.name))

    await session.commit()
    responses: list[RenderJobResponse] = []
    for job, v_name in created_jobs:
        await session.refresh(job)
        responses.append(_serialize_job(job, v_name))
        render_manager.schedule_job(
            job_id=job.id,
            max_parallel_renders=payload.max_parallel_renders,
            threads_per_worker=payload.threads_per_worker,
            use_gpu=payload.use_gpu,
            preferred_encoder=payload.preferred_encoder,
            force_continue=payload.force_continue,
            fallback_mode=payload.fallback_mode,
        )
    return responses


@router.get("/render/jobs", response_model=list[RenderJobResponse])
async def list_render_jobs(
    project_id: str | None = Query(default=None),
    session: AsyncSession = Depends(get_db_session),
) -> list[RenderJobResponse]:
    stmt = select(RenderJob).order_by(RenderJob.created_at.desc()).limit(100)
    if project_id:
        stmt = stmt.where(RenderJob.project_id == project_id)
    jobs = list((await session.scalars(stmt)).all())
    var_ids = list({j.variation_id for j in jobs})
    var_names: dict[str, str] = {}
    if var_ids:
        for v in (await session.scalars(select(PlaylistVariation).where(PlaylistVariation.id.in_(var_ids)))).all():
            var_names[v.id] = v.name
    return [_serialize_job(j, var_names.get(j.variation_id)) for j in jobs]


@router.post("/render/jobs/{job_id}/cancel")
async def cancel_render_job(job_id: str) -> dict[str, object]:
    from app.main import AppError

    ok = await render_manager.cancel_job(job_id)
    if not ok:
        raise AppError("RENDER_JOB_NOT_FOUND", "Render job tidak ditemukan.", status_code=404)
    return {"id": job_id, "cancelled": True}


@router.post("/render/jobs/{job_id}/retry", response_model=RenderJobResponse)
async def retry_render_job(
    job_id: str,
    session: AsyncSession = Depends(get_db_session),
) -> RenderJobResponse:
    from app.main import AppError

    job = await session.get(RenderJob, job_id)
    if job is None:
        raise AppError("RENDER_JOB_NOT_FOUND", "Render job tidak ditemukan.", status_code=404)
    variation = await session.get(PlaylistVariation, job.variation_id)
    job.status = "queued"
    job.progress_pct = 0.0
    job.error_message = None
    job.started_at = None
    job.finished_at = datetime.now(UTC)
    await session.commit()
    await session.refresh(job)
    render_manager.schedule_job(
        job_id=job.id,
        force_continue=bool(job.force_fallback_mode),
        fallback_mode=job.force_fallback_mode,  # type: ignore[arg-type]
    )
    return _serialize_job(job, variation.name if variation else None)


@router.get("/events/render-stream")
async def stream_render_events() -> StreamingResponse:
    """Server-Sent Events endpoint pushing real-time multi-worker render telemetry."""
    queue = render_manager.broadcaster.subscribe()

    async def event_generator() -> AsyncIterator[str]:
        try:
            yield ": connected\n\n"
            while True:
                try:
                    msg = await asyncio.wait_for(queue.get(), timeout=15.0)
                    ev = msg["event"]
                    data = json.dumps(msg["data"], ensure_ascii=False)
                    yield f"event: {ev}\ndata: {data}\n\n"
                except TimeoutError:
                    yield ": keepalive\n\n"
        finally:
            render_manager.broadcaster.unsubscribe(queue)

    return StreamingResponse(
        event_generator(),
        media_type="text/event-stream",
        headers={"Cache-Control": "no-cache", "X-Accel-Buffering": "no"},
    )
