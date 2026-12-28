"""Tests for Task T1.2 (SQLite WAL mode, PRAGMAs, auto-migration, and ORM constraints)."""

from __future__ import annotations

from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import inspect, text
from sqlalchemy.exc import IntegrityError

from app.db.models import (
    EffectPreset,
    EffectStack,
    MediaAsset,
    PlaylistVariation,
    Project,
    RenderJob,
)
from app.db.session import (
    create_session_factory,
    create_sqlite_async_engine,
    dispose_db,
    init_db,
)
from app.main import create_app

EXPECTED_TABLES = {
    "projects",
    "media_assets",
    "playlist_variations",
    "effect_presets",
    "effect_stacks",
    "render_jobs",
}


async def test_auto_migration_and_wal_pragmas(tmp_path: Path) -> None:
    db_file = tmp_path / "workspace" / "playlist_gens.db"
    test_engine = create_sqlite_async_engine(db_file)
    try:
        await init_db(test_engine)
        assert db_file.is_file()

        async with test_engine.connect() as conn:
            table_names = await conn.run_sync(
                lambda sync_conn: set(inspect(sync_conn).get_table_names())
            )
            assert EXPECTED_TABLES.issubset(table_names)

            journal_mode = (await conn.execute(text("PRAGMA journal_mode;"))).scalar_one()
            busy_timeout = (await conn.execute(text("PRAGMA busy_timeout;"))).scalar_one()
            foreign_keys = (await conn.execute(text("PRAGMA foreign_keys;"))).scalar_one()

            assert str(journal_mode).lower() == "wal"
            assert int(busy_timeout) == 5000
            assert int(foreign_keys) == 1
    finally:
        await dispose_db(test_engine)


async def test_orm_crud_unique_variation_and_cascade(tmp_path: Path) -> None:
    db_file = tmp_path / "test_orm.db"
    test_engine = create_sqlite_async_engine(db_file)
    session_factory = create_session_factory(test_engine)
    try:
        await init_db(test_engine)

        async with session_factory() as session:
            stack = EffectStack(name="Club Bass Stack", layers_json="[]")
            preset = EffectPreset(
                name="DJ Bass Bounce",
                effect_type="dj_bass_bounce",
                is_builtin=True,
                trigger_mode="audio_reactive",
                params_json='{"intensity": 0.7}',
            )
            session.add_all([stack, preset])
            await session.flush()

            proj_a = Project(
                name="Lo-Fi Night",
                source_dir=str(tmp_path / "src_a"),
                output_dir=str(tmp_path / "out_a"),
                visual_mode="video",
                active_stack_id=stack.id,
            )
            proj_b = Project(
                name="Synthwave Ride",
                source_dir=str(tmp_path / "src_b"),
                output_dir=str(tmp_path / "out_b"),
                visual_mode="image",
            )
            session.add_all([proj_a, proj_b])
            await session.flush()

            asset = MediaAsset(
                project_id=proj_a.id,
                media_type="audio",
                file_path=str(tmp_path / "src_a" / "track1.mp3"),
                file_name="track1.mp3",
                file_hash="a" * 64,
                duration_sec=184.5,
            )
            var_a1 = PlaylistVariation(
                project_id=proj_a.id,
                variation_index=1,
                name="Variation #1",
                track_ids_json='["t1","t2"]',
                sequence_hash="hash_seq_01",
                estimated_duration_sec=360.0,
            )
            # Identical sequence_hash in a DIFFERENT project must be allowed
            var_b1 = PlaylistVariation(
                project_id=proj_b.id,
                variation_index=1,
                name="Variation #1",
                track_ids_json='["t1","t2"]',
                sequence_hash="hash_seq_01",
                estimated_duration_sec=360.0,
            )
            session.add_all([asset, var_a1, var_b1])
            await session.flush()

            job = RenderJob(
                project_id=proj_a.id,
                variation_id=var_a1.id,
                status="queued",
                progress_pct=0.0,
            )
            session.add(job)
            await session.commit()
            proj_a_id = proj_a.id

        # Duplicate sequence_hash inside the SAME project must raise IntegrityError
        async with session_factory() as session:
            dup_var = PlaylistVariation(
                project_id=proj_a_id,
                variation_index=2,
                name="Duplicate Variation",
                track_ids_json='["t1","t2"]',
                sequence_hash="hash_seq_01",
                estimated_duration_sec=360.0,
            )
            session.add(dup_var)
            with pytest.raises(IntegrityError):
                await session.commit()
            await session.rollback()

        # Deleting project A must cascade-delete its assets, variations, and render_jobs
        async with session_factory() as session:
            proj_to_delete = await session.get(Project, proj_a_id)
            assert proj_to_delete is not None
            await session.delete(proj_to_delete)
            await session.commit()

        async with test_engine.connect() as conn:
            remaining_assets = (
                await conn.execute(text("SELECT COUNT(*) FROM media_assets;"))
            ).scalar_one()
            remaining_jobs = (
                await conn.execute(text("SELECT COUNT(*) FROM render_jobs;"))
            ).scalar_one()
            remaining_vars = (
                await conn.execute(text("SELECT COUNT(*) FROM playlist_variations;"))
            ).scalar_one()
            assert remaining_assets == 0
            assert remaining_jobs == 0
            # Project B's variation remains untouched
            assert remaining_vars == 1
    finally:
        await dispose_db(test_engine)


def test_app_lifespan_creates_default_workspace_wal_db() -> None:
    from app.config import settings

    test_app = create_app()
    with TestClient(test_app) as client:
        resp = client.get("/api/v1/system/health")
        assert resp.status_code == 200

    assert settings.db_path.is_file()
