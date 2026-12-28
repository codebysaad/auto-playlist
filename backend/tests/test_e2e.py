"""Final E2E QA Audit tests for Task T8.3 (Static SPA, Cleanup, Interrupted Recovery, Fallbacks)."""

from __future__ import annotations

import os
import time
from collections.abc import AsyncIterator
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.config import settings
from app.core.cleanup import cleanup_temp_files
from app.core.render_manager import RenderManager
from app.db.models import MediaAsset, PlaylistVariation, Project, RenderJob
from app.db.session import (
    AsyncSessionLocal,
    create_session_factory,
    create_sqlite_async_engine,
    dispose_db,
    get_db_session,
    init_db,
)
from app.main import create_app


def test_single_server_serves_spa_without_external_cdn() -> None:
    app = create_app()
    with TestClient(app) as client:
        root_resp = client.get("/")
        assert root_resp.status_code == 200
        html = root_resp.text
        assert "<!doctype html>" in html.lower()
        assert "fonts.googleapis.com" not in html
        assert "unpkg.com" not in html
        assert "cdn.jsdelivr.net" not in html

        # SPA fallback returns index.html for client-side routes, 404 for unknown /api routes.
        spa_resp = client.get("/render-monitor")
        assert spa_resp.status_code == 200
        assert "root" in spa_resp.text

        api_404 = client.get("/api/v1/does-not-exist-qa")
        assert api_404.status_code == 404
        assert api_404.json()["error_code"] == "HTTP_404"


def test_cleanup_removes_only_stale_temp_files(tmp_path: Path) -> None:
    temp_dir = tmp_path / "temp"
    previews_dir = temp_dir / "previews"
    previews_dir.mkdir(parents=True)

    stale_wav = temp_dir / "master_old.wav"
    fresh_wav = temp_dir / "master_new.wav"
    stale_clip = previews_dir / "oldclip.mp4"
    stale_wav.write_bytes(b"wav")
    fresh_wav.write_bytes(b"wav")
    stale_clip.write_bytes(b"mp4")

    old_ts = time.time() - 7200.0
    os.utime(stale_wav, (old_ts, old_ts))
    os.utime(stale_clip, (old_ts, old_ts))

    removed = cleanup_temp_files(temp_dir=temp_dir, max_age_seconds=3600.0, include_previews=True)
    assert removed == 2
    assert not stale_wav.exists()
    assert not stale_clip.exists()
    assert fresh_wav.exists()


async def test_interrupted_job_recovery_and_looping_off_validation(tmp_path: Path) -> None:
    await init_db()
    vid_file = tmp_path / "short_loop.mp4"
    vid_file.write_bytes(b"dummy")

    async with AsyncSessionLocal() as session:
        proj = Project(
            name="QA Recovery Project",
            source_dir=str(tmp_path),
            output_dir=str(tmp_path),
            visual_mode="video",
            visual_config_json='{"loop_visual": false, "fallback_mode": "black_screen"}',
        )
        session.add(proj)
        await session.flush()

        asset = MediaAsset(
            project_id=proj.id,
            media_type="video",
            file_path=str(vid_file),
            file_name=vid_file.name,
            file_hash="qa_hash_vid",
            duration_sec=5.0,
            width=1280,
            height=720,
            fps=30.0,
        )
        var = PlaylistVariation(
            project_id=proj.id,
            variation_index=1,
            name="Variasi QA #1",
            track_ids_json="[]",
            sequence_hash=f"qa_seq_{time.time_ns()}",
            estimated_duration_sec=30.0,
        )
        session.add_all([asset, var])
        await session.flush()

        job = RenderJob(
            project_id=proj.id,
            variation_id=var.id,
            status="rendering",
            progress_pct=42.0,
        )
        session.add(job)
        await session.commit()
        proj_id, var_id, job_id = proj.id, var.id, job.id

    try:
        # 1. Startup recovery must mark running job as 'interrupted'.
        manager = RenderManager()
        recovered = await manager.recover_interrupted_jobs()
        assert recovered >= 1
        async with AsyncSessionLocal() as session:
            reloaded_job = await session.get(RenderJob, job_id)
            assert reloaded_job is not None
            assert reloaded_job.status == "interrupted"

        # 2. /render/validate must report VISUAL_SHORTER_THAN_AUDIO (5s video vs 30s audio).
        app = create_app()
        with TestClient(app) as client:
            val_resp = client.post(
                "/api/v1/render/validate",
                json={"project_id": proj_id, "variation_ids": [var_id]},
            )
            assert val_resp.status_code == 200
            body = val_resp.json()
            assert body["ok"] is False
            assert body["error_code"] == "VISUAL_SHORTER_THAN_AUDIO"
            assert body["issues"][0]["shortfall_sec"] == 25.0

            # /render/start without force_continue must return 409.
            start_blocked = client.post(
                "/api/v1/render/start",
                json={"project_id": proj_id, "variation_ids": [var_id], "force_continue": False},
            )
            assert start_blocked.status_code == 409
            assert start_blocked.json()["error_code"] == "VISUAL_SHORTER_THAN_AUDIO"
    finally:
        async with AsyncSessionLocal() as session:
            proj_del = await session.get(Project, proj_id)
            if proj_del is not None:
                await session.delete(proj_del)
                await session.commit()
