"""Tests for Task T3.2 (playlist variation API, per-project uniqueness, capacity, deletion)."""

from __future__ import annotations

from collections.abc import AsyncIterator
from pathlib import Path
from typing import Any

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession, async_sessionmaker

from app.core.playlist_gen import estimate_playlist_duration
from app.db.models import MediaAsset
from app.db.session import (
    create_session_factory,
    create_sqlite_async_engine,
    dispose_db,
    get_db_session,
    init_db,
)
from app.main import create_app

TRACK_NAMES = ["a_intro.mp3", "b_groove.mp3", "c_drift.mp3", "d_rain.mp3", "e_outro.mp3"]


async def _seed_audio(
    factory: async_sessionmaker[AsyncSession],
    project_id: str,
    folder: Path,
) -> dict[str, str]:
    """Insert 5 scanned audio assets; return mapping file_name -> asset_id."""
    async with factory() as session:
        rows = [
            MediaAsset(
                project_id=project_id,
                media_type="audio",
                file_path=str(folder / name),
                file_name=name,
                file_hash=f"{idx:064d}",
                duration_sec=120.0 + idx * 10.0,
            )
            for idx, name in enumerate(TRACK_NAMES)
        ]
        session.add_all(rows)
        await session.commit()
        return {r.file_name: r.id for r in rows}


def _create_project(client: TestClient, name: str, folder: Path) -> str:
    resp = client.post(
        "/api/v1/projects",
        json={
            "name": name,
            "source_dir": str(folder),
            "audio_config": {"crossfade_sec": 4.0, "target_lufs": -14.0, "true_peak_dbtp": -1.0},
        },
    )
    assert resp.status_code == 201
    return str(resp.json()["id"])


def _generate(client: TestClient, pid: str, k: int, m: int, seed: int) -> dict[str, Any]:
    resp = client.post(
        f"/api/v1/projects/{pid}/variations/generate",
        json={"songs_per_playlist": k, "variation_count": m, "seed": seed},
    )
    assert resp.status_code == 200, resp.text
    body: dict[str, Any] = resp.json()
    return body


async def test_variation_batches_unique_per_project_and_capacity(tmp_path: Path) -> None:
    engine = create_sqlite_async_engine(tmp_path / "variations.db")
    factory = create_session_factory(engine)
    await init_db(engine)
    folder = tmp_path / "music"
    folder.mkdir()

    app = create_app()

    async def override_db() -> AsyncIterator[AsyncSession]:
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_db

    try:
        with TestClient(app) as client:
            pid_a = _create_project(client, "Project A", folder)
            pid_b = _create_project(client, "Project B", folder)
            ids_a = await _seed_audio(factory, pid_a, folder)
            await _seed_audio(factory, pid_b, folder)

            # Three batches of 20 fill P(5, 3) = 60 completely, without a single repeated hash.
            all_hashes: list[str] = []
            first_batch_hashes: list[str] = []
            for batch_no, seed in enumerate((11, 22, 33)):
                body = _generate(client, pid_a, k=3, m=20, seed=seed)
                assert body["generated_count"] == 20
                assert body["total_capacity"] == 60
                assert body["existing_count_before"] == batch_no * 20
                assert body["remaining_capacity_after"] == 60 - (batch_no + 1) * 20
                variations = body["variations"]
                hashes = [str(v["sequence_hash"]) for v in variations]
                if batch_no == 0:
                    first_batch_hashes = hashes
                    sample = variations[0]
                    durations = [float(t["duration_sec"]) for t in sample["tracks"]]
                    expected = estimate_playlist_duration(durations, crossfade_sec=4.0)
                    assert sample["estimated_duration_sec"] == expected
                    assert all(t["asset_id"] in ids_a.values() for t in sample["tracks"])
                all_hashes.extend(hashes)
            assert len(all_hashes) == 60
            assert len(set(all_hashes)) == 60

            # Capacity exhausted -> structured 409 error with remaining_capacity 0.
            full = client.post(
                f"/api/v1/projects/{pid_a}/variations/generate",
                json={"songs_per_playlist": 3, "variation_count": 1},
            )
            assert full.status_code == 409
            assert full.json()["error_code"] == "INSUFFICIENT_PERMUTATION_CAPACITY"
            assert full.json()["details"]["remaining_capacity"] == 0

            # Listing returns 60 variations with sequential indices.
            listed = client.get(f"/api/v1/projects/{pid_a}/variations").json()
            assert [v["variation_index"] for v in listed] == list(range(1, 61))
            assert listed[0]["name"] == "Variasi #001"

            # A different project may store the very same order (same seed -> same hashes).
            body_b = _generate(client, pid_b, k=3, m=20, seed=11)
            hashes_b = [str(v["sequence_hash"]) for v in body_b["variations"]]
            assert hashes_b == first_batch_hashes

            # K = 2 is a separate permutation space: P(5, 2) = 20 still fully available.
            body_k2 = _generate(client, pid_a, k=2, m=20, seed=5)
            assert body_k2["existing_count_before"] == 0
            assert body_k2["sampling_mode"] == "dense"

            # Deleting one K=3 variation frees exactly that slot; regeneration recovers it.
            target = listed[7]
            del_resp = client.delete(f"/api/v1/projects/{pid_a}/variations/{target['id']}")
            assert del_resp.status_code == 200
            assert del_resp.json()["deleted_ids"] == [target["id"]]
            refill = _generate(client, pid_a, k=3, m=1, seed=1)
            assert refill["variations"][0]["sequence_hash"] == target["sequence_hash"]

            # Removing an audio asset marks referencing variations as having missing tracks.
            async with factory() as session:
                asset = await session.get(MediaAsset, ids_a["a_intro.mp3"])
                assert asset is not None
                await session.delete(asset)
                await session.commit()
            after = client.get(f"/api/v1/projects/{pid_a}/variations").json()
            assert any(v["has_missing_tracks"] for v in after)
            missing_slot = next(t for v in after for t in v["tracks"] if t["is_missing"])
            assert missing_slot["file_name"] is None

            # Bulk delete clears every variation of project A only.
            bulk = client.delete(f"/api/v1/projects/{pid_a}/variations")
            assert bulk.status_code == 200
            assert bulk.json()["deleted_count"] == 80
            assert client.get(f"/api/v1/projects/{pid_a}/variations").json() == []
            assert len(client.get(f"/api/v1/projects/{pid_b}/variations").json()) == 20
    finally:
        await dispose_db(engine)


async def test_variation_api_validation_errors(tmp_path: Path) -> None:
    engine = create_sqlite_async_engine(tmp_path / "variations_err.db")
    factory = create_session_factory(engine)
    await init_db(engine)
    folder = tmp_path / "empty_music"
    folder.mkdir()

    app = create_app()

    async def override_db() -> AsyncIterator[AsyncSession]:
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_db

    try:
        with TestClient(app) as client:
            pid = _create_project(client, "Empty Project", folder)

            no_audio = client.post(
                f"/api/v1/projects/{pid}/variations/generate",
                json={"songs_per_playlist": 2, "variation_count": 1},
            )
            assert no_audio.status_code == 400
            assert no_audio.json()["error_code"] == "NO_AUDIO_TRACKS_AVAILABLE"

            await _seed_audio(factory, pid, folder)
            too_many = client.post(
                f"/api/v1/projects/{pid}/variations/generate",
                json={"songs_per_playlist": 6, "variation_count": 1},
            )
            assert too_many.status_code == 400
            assert too_many.json()["error_code"] == "INVALID_SONGS_PER_PLAYLIST"

            bad_body = client.post(
                f"/api/v1/projects/{pid}/variations/generate",
                json={"songs_per_playlist": 0, "variation_count": 1},
            )
            assert bad_body.status_code == 422
            assert bad_body.json()["error_code"] == "VALIDATION_ERROR"

            unknown_project = client.get("/api/v1/projects/does-not-exist/variations")
            assert unknown_project.status_code == 404
            assert unknown_project.json()["error_code"] == "PROJECT_NOT_FOUND"

            unknown_variation = client.delete(f"/api/v1/projects/{pid}/variations/nope")
            assert unknown_variation.status_code == 404
            assert unknown_variation.json()["error_code"] == "VARIATION_NOT_FOUND"
    finally:
        await dispose_db(engine)
