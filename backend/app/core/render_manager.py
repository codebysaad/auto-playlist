"""Parallel render worker pool, job lifecycle manager, and SSE event broadcaster."""

from __future__ import annotations

import asyncio
import json
import logging
import re
import threading
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.audio_engine import (
    AudioTrackInput,
    build_master_audio_wav,
    get_or_analyze_lufs_cached,
    write_tracklist_files,
)
from app.core.compositor import FrameCompositor, compile_layers_from_dicts
from app.core.hardware import probe_system_hardware
from app.core.render_pipeline import RenderProgressCallbackData, render_plan_with_audio
from app.core.variation_service import parse_track_ids
from app.core.variation_visuals import resolve_variation_visuals
from app.core.visual_planner import build_visual_plan
from app.db.models import EffectPreset, EffectStack, MediaAsset, PlaylistVariation, Project, RenderJob
from app.db.session import AsyncSessionLocal
from app.schemas.project import AudioConfig, FallbackMode, VisualConfig, VisualMode
from app.schemas.render import RenderJobResponse

logger = logging.getLogger(__name__)
_SAFE_STEM_RE = re.compile(r"[^A-Za-z0-9._-]+")


class RenderEventBroadcaster:
    """In-memory pub/sub fanning out JSON SSE messages to connected React clients."""

    def __init__(self) -> None:
        self._subscribers: set[asyncio.Queue[dict[str, Any]]] = set()

    def subscribe(self) -> asyncio.Queue[dict[str, Any]]:
        queue: asyncio.Queue[dict[str, Any]] = asyncio.Queue(maxsize=200)
        self._subscribers.add(queue)
        return queue

    def unsubscribe(self, queue: asyncio.Queue[dict[str, Any]]) -> None:
        self._subscribers.discard(queue)

    async def publish(self, event: str, data: dict[str, Any]) -> None:
        message = {"event": event, "data": data}
        stale: list[asyncio.Queue[dict[str, Any]]] = []
        for queue in list(self._subscribers):
            try:
                queue.put_nowait(message)
            except asyncio.QueueFull:
                stale.append(queue)
        for q in stale:
            self._subscribers.discard(q)


class RenderManager:
    """Orchestrates parallel render jobs with Semaphore throttling, Cancel, and Retry."""

    def __init__(self) -> None:
        self.broadcaster = RenderEventBroadcaster()
        self._cancel_events: dict[str, threading.Event] = {}
        self._tasks: dict[str, asyncio.Task[None]] = {}
        self._semaphore: asyncio.Semaphore | None = None
        self._max_parallel: int = 2

    def configure_pool(self, max_parallel_renders: int) -> None:
        safe = max(1, min(8, int(max_parallel_renders)))
        if self._semaphore is None or self._max_parallel != safe:
            self._max_parallel = safe
            self._semaphore = asyncio.Semaphore(safe)

    async def recover_interrupted_jobs(self) -> int:
        """Mark any jobs left in queued/preparing/rendering from a prior crash as interrupted."""
        async with AsyncSessionLocal() as session:
            stmt = (
                update(RenderJob)
                .where(RenderJob.status.in_(["queued", "preparing", "rendering"]))
                .values(
                    status="interrupted",
                    error_message="Aplikasi ditutup sebelum render selesai.",
                    finished_at=datetime.now(UTC),
                )
            )
            res = await session.execute(stmt)
            await session.commit()
            return int(res.rowcount or 0)

    def schedule_job(
        self,
        job_id: str,
        max_parallel_renders: int = 2,
        threads_per_worker: int = 2,
        use_gpu: bool = True,
        preferred_encoder: str | None = None,
        force_continue: bool = False,
        fallback_mode: FallbackMode | None = None,
    ) -> None:
        self.configure_pool(max_parallel_renders)
        cancel_ev = threading.Event()
        self._cancel_events[job_id] = cancel_ev
        task = asyncio.create_task(
            self._run_job_guarded(
                job_id=job_id,
                cancel_event=cancel_ev,
                threads_per_worker=threads_per_worker,
                use_gpu=use_gpu,
                preferred_encoder=preferred_encoder,
                force_continue=force_continue,
                fallback_mode=fallback_mode,
            )
        )
        self._tasks[job_id] = task

    async def cancel_job(self, job_id: str) -> bool:
        ev = self._cancel_events.get(job_id)
        if ev is not None:
            ev.set()
        async with AsyncSessionLocal() as session:
            job = await session.get(RenderJob, job_id)
            if job is None:
                return False
            if job.status in ("completed", "failed", "cancelled"):
                return True
            job.status = "cancelled"
            job.finished_at = datetime.now(UTC)
            await session.commit()
            await self.broadcaster.publish(
                "job_update",
                _serialize_job(job).model_dump(mode="json"),
            )
        return True

    async def _run_job_guarded(
        self,
        job_id: str,
        cancel_event: threading.Event,
        threads_per_worker: int,
        use_gpu: bool,
        preferred_encoder: str | None,
        force_continue: bool,
        fallback_mode: FallbackMode | None,
    ) -> None:
        assert self._semaphore is not None
        try:
            async with self._semaphore:
                if cancel_event.is_set():
                    return
                await self._execute_job(
                    job_id=job_id,
                    cancel_event=cancel_event,
                    threads_per_worker=threads_per_worker,
                    use_gpu=use_gpu,
                    preferred_encoder=preferred_encoder,
                    force_continue=force_continue,
                    fallback_mode=fallback_mode,
                )
        finally:
            self._cancel_events.pop(job_id, None)
            self._tasks.pop(job_id, None)

    async def _execute_job(
        self,
        job_id: str,
        cancel_event: threading.Event,
        threads_per_worker: int,
        use_gpu: bool,
        preferred_encoder: str | None,
        force_continue: bool,
        fallback_mode: FallbackMode | None,
    ) -> None:
        loop = asyncio.get_running_loop()
        temp_wav: Path | None = None

        async with AsyncSessionLocal() as session:
            job = await session.get(RenderJob, job_id)
            if job is None:
                return
            project = await session.get(Project, job.project_id)
            variation = await session.get(PlaylistVariation, job.variation_id)
            if project is None or variation is None:
                job.status = "failed"
                job.error_message = "Project atau variasi tidak ditemukan."
                job.finished_at = datetime.now(UTC)
                await session.commit()
                return

            job.status = "preparing"
            job.started_at = datetime.now(UTC)
            job.progress_pct = 2.0
            await session.commit()
            await self.broadcaster.publish("job_update", _serialize_job(job, variation.name).model_dump(mode="json"))

            try:
                audio_cfg = AudioConfig.model_validate_json(project.audio_config_json)
                visual_cfg = VisualConfig.model_validate_json(project.visual_config_json)
                v_mode: VisualMode = "image" if project.visual_mode == "image" else "video"

                track_ids = parse_track_ids(variation.track_ids_json)
                assets = list(
                    (await session.scalars(select(MediaAsset).where(MediaAsset.project_id == project.id))).all()
                )
                by_id = {a.id: a for a in assets}
                audio_inputs: list[AudioTrackInput] = []
                for tid in track_ids:
                    a = by_id.get(tid)
                    if a is None or not Path(a.file_path).is_file():
                        raise RuntimeError(f"File audio tidak ditemukan di disk untuk track ID '{tid}'.")
                    lufs, _ = await get_or_analyze_lufs_cached(
                        session, a, audio_cfg.target_lufs, audio_cfg.true_peak_dbtp
                    )
                    audio_inputs.append(
                        AudioTrackInput(
                            asset_id=a.id,
                            file_path=Path(a.file_path),
                            file_name=a.file_name,
                            file_hash=a.file_hash,
                            duration_sec=float(a.duration_sec or 0.0),
                            lufs=lufs,
                        )
                    )

                safe_name = _SAFE_STEM_RE.sub("_", f"{project.name}_{variation.name}").strip("_") or job.id
                settings.temp_dir.mkdir(parents=True, exist_ok=True)
                temp_wav = settings.temp_dir / f"master_{job.id}.wav"

                master = await asyncio.to_thread(
                    build_master_audio_wav,
                    audio_inputs,
                    temp_wav,
                    variation.name,
                    variation.sequence_hash,
                    audio_cfg.target_lufs,
                    audio_cfg.true_peak_dbtp,
                    audio_cfg.crossfade_sec,
                    None,
                    threads_per_worker,
                )

                visual_cfg, visual_inputs, v_mode = await resolve_variation_visuals(
                    project, variation, assets
                )
                plan = build_visual_plan(
                    visual_mode=v_mode,
                    assets=visual_inputs,
                    config=visual_cfg,
                    target_duration_sec=master.total_duration_sec,
                    force_continue=force_continue or bool(job.force_fallback_mode),
                    fallback_mode_override=fallback_mode or job.force_fallback_mode,  # type: ignore[arg-type]
                )
                if plan.needs_fallback and not (force_continue or job.force_fallback_mode):
                    raise RuntimeError("VISUAL_SHORTER_THAN_AUDIO")

                compositor = await compile_project_compositor(session, project.active_stack_id)

                hw = probe_system_hardware()
                selected_encoder = "libx264"
                if use_gpu and hw.gpu_acceleration_available:
                    if preferred_encoder and preferred_encoder in hw.available_encoders:
                        selected_encoder = preferred_encoder
                    elif hw.preferred_encoder:
                        selected_encoder = hw.preferred_encoder

                out_dir = Path(project.output_dir)
                out_dir.mkdir(parents=True, exist_ok=True)
                out_mp4 = out_dir / f"{safe_name}.mp4"
                out_txt = out_dir / f"{safe_name}.txt"
                out_json = out_dir / f"{safe_name}.json"

                job.status = "rendering"
                job.encoder_used = selected_encoder
                job.progress_pct = 5.0
                await session.commit()
                await self.broadcaster.publish("job_update", _serialize_job(job, variation.name).model_dump(mode="json"))

                def on_progress(p: RenderProgressCallbackData) -> None:
                    scaled = 5.0 + (p.progress_pct * 0.95)
                    payload = {
                        "id": job.id,
                        "project_id": job.project_id,
                        "variation_id": job.variation_id,
                        "variation_name": variation.name,
                        "status": "rendering",
                        "progress_pct": round(scaled, 2),
                        "current_fps": p.current_fps,
                        "eta_sec": p.eta_sec,
                        "encoder_used": p.encoder_used,
                    }
                    asyncio.run_coroutine_threadsafe(
                        self.broadcaster.publish("worker_telemetry", payload), loop
                    )

                final_enc = await asyncio.to_thread(
                    render_plan_with_audio,
                    plan,
                    master.master_wav_path,
                    out_mp4,
                    selected_encoder,
                    threads_per_worker,
                    visual_cfg.ken_burns_enabled,
                    compositor,
                    0.0,
                    None,
                    cancel_event,
                    on_progress,
                    True,
                )

                write_tracklist_files(master, out_txt, out_json)

                job.status = "completed"
                job.progress_pct = 100.0
                job.eta_sec = 0.0
                job.encoder_used = final_enc
                job.output_video_path = str(out_mp4.resolve())
                job.output_txt_path = str(out_txt.resolve())
                job.output_json_path = str(out_json.resolve())
                job.finished_at = datetime.now(UTC)
                await session.commit()
                await self.broadcaster.publish("job_completed", _serialize_job(job, variation.name).model_dump(mode="json"))

            except InterruptedError:
                job.status = "cancelled"
                job.finished_at = datetime.now(UTC)
                await session.commit()
                await self.broadcaster.publish("job_update", _serialize_job(job, variation.name).model_dump(mode="json"))
            except Exception as exc:
                logger.exception("Render job %s failed", job_id)
                job.status = "failed"
                job.error_message = str(exc)
                job.finished_at = datetime.now(UTC)
                await session.commit()
                await self.broadcaster.publish("job_failed", _serialize_job(job, variation.name).model_dump(mode="json"))
            finally:
                if temp_wav is not None and temp_wav.is_file():
                    try:
                        temp_wav.unlink()
                    except OSError:
                        pass


async def compile_project_compositor(
    session: AsyncSession,
    stack_id: str | None,
) -> FrameCompositor | None:
    """Resolve an EffectStack ID from SQLite into a runnable FrameCompositor."""
    if not stack_id:
        return None
    stack = await session.get(EffectStack, stack_id)
    if stack is None:
        return None
    try:
        raw_layers = json.loads(stack.layers_json)
    except json.JSONDecodeError:
        return None
    if not isinstance(raw_layers, list) or not raw_layers:
        return None

    presets = {p.id: p for p in (await session.scalars(select(EffectPreset))).all()}
    resolved_specs: list[dict[str, Any]] = []
    for layer in raw_layers:
        if not isinstance(layer, dict) or not layer.get("enabled", True):
            continue
        preset = presets.get(str(layer.get("preset_id", "")))
        if preset is None:
            continue
        try:
            base_params = json.loads(preset.params_json)
        except json.JSONDecodeError:
            base_params = {}
        resolved_specs.append(
            {
                "effect_type": preset.effect_type,
                "enabled": True,
                "opacity": layer.get("opacity", 1.0),
                "blend_mode": layer.get("blend_mode", "normal"),
                "trigger_mode": layer.get("trigger_mode_override") or preset.trigger_mode,
                "params": {**base_params, **(layer.get("params_override") or {})},
                "lfo_hz": layer.get("lfo_hz", 1.0),
            }
        )
    compiled = compile_layers_from_dicts(resolved_specs)
    return FrameCompositor(compiled) if compiled else None


def _serialize_job(job: RenderJob, variation_name: str | None = None) -> RenderJobResponse:
    return RenderJobResponse(
        id=job.id,
        project_id=job.project_id,
        variation_id=job.variation_id,
        variation_name=variation_name,
        status=job.status,  # type: ignore[arg-type]
        progress_pct=job.progress_pct,
        current_fps=job.current_fps,
        eta_sec=job.eta_sec,
        encoder_used=job.encoder_used,
        force_fallback_mode=job.force_fallback_mode,  # type: ignore[arg-type]
        output_video_path=job.output_video_path,
        output_txt_path=job.output_txt_path,
        output_json_path=job.output_json_path,
        error_message=job.error_message,
        created_at=job.created_at,
        started_at=job.started_at,
        finished_at=job.finished_at,
    )


render_manager = RenderManager()
