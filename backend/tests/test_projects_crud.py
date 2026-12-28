"""Tests for Task T2.1 (CRUD Project API, SQLite persistence, config updates, mode switch)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.models import EffectStack, MediaAsset
from app.db.session import (
    create_session_factory,
    create_sqlite_async_engine,
    dispose_db,
    get_db_session,
    init_db,
)
from app.main import create_app


async def test_project_crud_lifecycle_and_sqlite_persistence(tmp_path: Path) -> None:
    db_file = tmp_path / "projects_crud.db"
    test_engine = create_sqlite_async_engine(db_file)
    session_factory = create_session_factory(test_engine)
    await init_db(test_engine)

    source_dir = tmp_path / "lofi_source"
    source_dir.mkdir()
    alt_source_dir = tmp_path / "chillhop_source"
    alt_source_dir.mkdir()
    output_dir = tmp_path / "renders_out"

    test_app = create_app()

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    test_app.dependency_overrides[get_db_session] = override_get_db

    try:
        with TestClient(test_app) as client:
            # 1. Initial list is empty
            list_empty = client.get("/api/v1/projects")
            assert list_empty.status_code == 200
            assert list_empty.json() == []

            # 2. Create project with custom configs
            create_resp = client.post(
                "/api/v1/projects",
                json={
                    "name": "  Lo-Fi Study Session  ",
                    "source_dir": str(source_dir),
                    "output_dir": str(output_dir),
                    "visual_mode": "video",
                    "audio_config": {
                        "crossfade_sec": 4.5,
                        "target_lufs": -16.0,
                        "true_peak_dbtp": -1.5,
                    },
                    "visual_config": {
                        "output_width": 1280,
                        "output_height": 720,
                        "fps": 24,
                        "aspect_ratio_mode": "fit_blur",
                        "loop_visual": False,
                        "fallback_mode": "freeze_frame",
                        "video_strategy": "mix_all",
                    },
                },
            )
            assert create_resp.status_code == 201
            created = create_resp.json()
            project_id = created["id"]
            assert created["name"] == "Lo-Fi Study Session"
            assert created["source_dir"] == str(source_dir.resolve())
            assert created["output_dir"] == str(output_dir.resolve())
            assert created["visual_mode"] == "video"
            assert created["audio_config"]["crossfade_sec"] == 4.5
            assert created["audio_config"]["target_lufs"] == -16.0
            assert created["visual_config"]["output_width"] == 1280
            assert created["visual_config"]["aspect_ratio_mode"] == "fit_blur"
            assert created["visual_config"]["loop_visual"] is False
            assert created["visual_config"]["fallback_mode"] == "freeze_frame"

            # 3. Seed one audio + one video asset and one stack to test detail & mode switch
            async with session_factory() as session:
                stack = EffectStack(name="Warm Glow", layers_json="[]")
                session.add(stack)
                await session.flush()
                stack_id = stack.id

                session.add_all(
                    [
                        MediaAsset(
                            project_id=project_id,
                            media_type="audio",
                            file_path=str(source_dir / "beat1.mp3"),
                            file_name="beat1.mp3",
                            file_hash="1" * 64,
                            duration_sec=120.0,
                        ),
                        MediaAsset(
                            project_id=project_id,
                            media_type="video",
                            file_path=str(source_dir / "bg.mp4"),
                            file_name="bg.mp4",
                            file_hash="2" * 64,
                            duration_sec=15.0,
                            width=1920,
                            height=1080,
                            fps=30.0,
                        ),
                    ]
                )
                await session.commit()

            # 4. Read list & detail counts
            list_resp = client.get("/api/v1/projects")
            assert list_resp.status_code == 200
            items = list_resp.json()
            assert len(items) == 1
            assert items[0]["audio_count"] == 1
            assert items[0]["visual_count"] == 1

            detail_resp = client.get(f"/api/v1/projects/{project_id}")
            assert detail_resp.status_code == 200
            assert len(detail_resp.json()["media_assets"]) == 2

            # 5. PATCH update: switch visual_mode -> 'image', bind active_stack_id, change source_dir
            patch_resp = client.patch(
                f"/api/v1/projects/{project_id}",
                json={
                    "name": "Chillhop Static Wallpaper",
                    "source_dir": str(alt_source_dir),
                    "visual_mode": "image",
                    "active_stack_id": stack_id,
                    "visual_config": {
                        "output_width": 1920,
                        "output_height": 1080,
                        "fps": 30,
                        "aspect_ratio_mode": "fill_crop",
                        "loop_visual": True,
                        "fallback_mode": "black_screen",
                        "image_duration_mode": "fixed_seconds",
                        "fixed_image_seconds": 12.0,
                        "image_crossfade_sec": 1.5,
                        "ken_burns_enabled": True,
                    },
                },
            )
            assert patch_resp.status_code == 200
            updated = patch_resp.json()
            assert updated["name"] == "Chillhop Static Wallpaper"
            assert updated["source_dir"] == str(alt_source_dir.resolve())
            assert updated["visual_mode"] == "image"
            assert updated["active_stack_id"] == stack_id
            # Incompatible 'video' asset was purged on mode switch; 'audio' asset preserved!
            assert updated["audio_count"] == 1
            assert updated["visual_count"] == 0
            assert len(updated["media_assets"]) == 1
            assert updated["media_assets"][0]["media_type"] == "audio"

            # 6. Unbind active_stack_id by patching explicit null
            unbind_resp = client.patch(
                f"/api/v1/projects/{project_id}",
                json={"active_stack_id": None},
            )
            assert unbind_resp.status_code == 200
            assert unbind_resp.json()["active_stack_id"] is None

            # 7. Delete project and verify 404 thereafter
            del_resp = client.delete(f"/api/v1/projects/{project_id}")
            assert del_resp.status_code == 200
            assert del_resp.json() == {"id": project_id, "deleted": True}

            after_del = client.get(f"/api/v1/projects/{project_id}")
            assert after_del.status_code == 404
            assert after_del.json()["error_code"] == "PROJECT_NOT_FOUND"
    finally:
        await dispose_db(test_engine)


async def test_project_validation_errors(tmp_path: Path) -> None:
    db_file = tmp_path / "projects_errors.db"
    test_engine = create_sqlite_async_engine(db_file)
    session_factory = create_session_factory(test_engine)
    await init_db(test_engine)

    valid_dir = tmp_path / "valid_media"
    valid_dir.mkdir()
    regular_file = tmp_path / "not_a_folder.txt"
    regular_file.write_text("hello", encoding="utf-8")

    test_app = create_app()

    async def override_get_db() -> AsyncIterator[AsyncSession]:
        async with session_factory() as session:
            yield session

    test_app.dependency_overrides[get_db_session] = override_get_db

    try:
        with TestClient(test_app) as client:
            # Missing source_dir -> SOURCE_DIR_NOT_FOUND
            missing_src = client.post(
                "/api/v1/projects",
                json={
                    "name": "Bad Source",
                    "source_dir": str(tmp_path / "does_not_exist"),
                },
            )
            assert missing_src.status_code == 400
            assert missing_src.json()["error_code"] == "SOURCE_DIR_NOT_FOUND"

            # Output dir pointing to a regular file -> INVALID_OUTPUT_DIR
            bad_out = client.post(
                "/api/v1/projects",
                json={
                    "name": "Bad Output",
                    "source_dir": str(valid_dir),
                    "output_dir": str(regular_file),
                },
            )
            assert bad_out.status_code == 400
            assert bad_out.json()["error_code"] == "INVALID_OUTPUT_DIR"

            # Odd video dimensions -> 422 VALIDATION_ERROR
            odd_dim = client.post(
                "/api/v1/projects",
                json={
                    "name": "Odd Resolution",
                    "source_dir": str(valid_dir),
                    "visual_config": {"output_width": 1921, "output_height": 1080},
                },
            )
            assert odd_dim.status_code == 422
            assert odd_dim.json()["error_code"] == "VALIDATION_ERROR"

            # Non-existent active_stack_id -> 404 EFFECT_STACK_NOT_FOUND
            bad_stack = client.post(
                "/api/v1/projects",
                json={
                    "name": "Missing Stack",
                    "source_dir": str(valid_dir),
                    "active_stack_id": "non-existent-stack-uuid",
                },
            )
            assert bad_stack.status_code == 404
            assert bad_stack.json()["error_code"] == "EFFECT_STACK_NOT_FOUND"
    finally:
        await dispose_db(test_engine)
