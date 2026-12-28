"""Tests for importing curated themed playlist JSON files (.md brief -> .mp3 mapping)."""

from __future__ import annotations

import json
from collections.abc import AsyncIterator
from pathlib import Path

from fastapi.testclient import TestClient
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.playlist_import import (
    extract_leading_sequence_number,
    map_brief_to_mp3_name,
)
from app.db.models import MediaAsset
from app.db.session import (
    create_session_factory,
    create_sqlite_async_engine,
    dispose_db,
    get_db_session,
    init_db,
)
from app.main import create_app


def test_map_brief_to_mp3_name() -> None:
    assert (
        map_brief_to_mp3_name("001-the-last-seat-at-the-auction.md")
        == "001-the-last-seat-at-the-auction.mp3"
    )
    assert map_brief_to_mp3_name("sub/folder/018-feed-store.MD") == "018-feed-store.mp3"
    assert map_brief_to_mp3_name("034-keep-the-change.mp3") == "034-keep-the-change.mp3"
    assert map_brief_to_mp3_name("005-a-map-in-the-glovebox") == "005-a-map-in-the-glovebox.mp3"
    assert extract_leading_sequence_number("001-the-last-seat.md") == 1
    assert extract_leading_sequence_number("018") == 18
    assert extract_leading_sequence_number("7_renamed_track.mp3") == 7
    assert extract_leading_sequence_number("no-number-prefix.mp3") is None


async def test_import_themed_playlists_json_maps_md_to_mp3_and_handles_dupes(
    tmp_path: Path,
) -> None:
    engine = create_sqlite_async_engine(tmp_path / "import_test.db")
    factory = create_session_factory(engine)
    await init_db(engine)

    media_dir = tmp_path / "songs"
    media_dir.mkdir()

    app = create_app()

    async def override_db() -> AsyncIterator[AsyncSession]:
        async with factory() as session:
            yield session

    app.dependency_overrides[get_db_session] = override_db

    try:
        with TestClient(app) as client:
            proj = client.post(
                "/api/v1/projects",
                json={
                    "name": "County Line Storyhouse",
                    "source_dir": str(media_dir),
                    "audio_config": {"crossfade_sec": 3.0, "target_lufs": -14.0, "true_peak_dbtp": -1.0},
                },
            )
            assert proj.status_code == 201
            pid = str(proj.json()["id"])

            async with factory() as session:
                session.add_all(
                    [
                        MediaAsset(
                            project_id=pid,
                            media_type="audio",
                            file_path=str(media_dir / "001-the-last-seat-at-the-auction.mp3"),
                            file_name="001-the-last-seat-at-the-auction.mp3",
                            file_hash="a" * 64,
                            duration_sec=180.0,
                        ),
                        MediaAsset(
                            project_id=pid,
                            media_type="audio",
                            file_path=str(media_dir / "018-last-call-at-the-feed-store.mp3"),
                            file_name="018-last-call-at-the-feed-store.mp3",
                            file_hash="b" * 64,
                            duration_sec=200.0,
                        ),
                        MediaAsset(
                            project_id=pid,
                            media_type="audio",
                            file_path=str(media_dir / "5_different_slug_name.mp3"),
                            file_name="5_different_slug_name.mp3",
                            file_hash="c" * 64,
                            duration_sec=190.0,
                        ),
                    ]
                )
                await session.commit()

            payload = {
                "brand": "County Line Storyhouse",
                "playlists": [
                    {
                        "id": "PL01",
                        "title": "Small-Town Kindness",
                        "tracks": [
                            {
                                "id": "001",
                                "title": "The Last Seat at the Auction",
                                "brief": "001-the-last-seat-at-the-auction.md",
                            },
                            {
                                "id": "018",
                                "title": "Last Call at the Feed Store",
                                "brief": "018-last-call-at-the-feed-store.md",
                            },
                            {
                                "id": "099",
                                "title": "Missing Track",
                                "brief": "099-missing-track.md",
                            },
                        ],
                    },
                    {
                        "id": "PL02",
                        "title": "Family Keepsakes",
                        "tracks": [
                            {
                                "id": "005",
                                "title": "A Map in the Glovebox",
                                "brief": "005-a-map-in-the-glovebox.md",
                            }
                        ],
                    },
                ],
            }
            raw = json.dumps(payload).encode("utf-8")

            resp = client.post(
                f"/api/v1/projects/{pid}/variations/import",
                files={"file": ("county-line-themed-playlists.json", raw, "application/json")},
            )
            assert resp.status_code == 200, resp.text
            body = resp.json()
            assert body["imported_count"] == 2
            assert body["skipped_duplicate_count"] == 0
            assert body["skipped_empty_count"] == 0
            assert len(body["missing_tracks"]) == 1
            assert body["missing_tracks"][0]["expected_file_name"] == "099-missing-track.mp3"

            assert body["variations"][0]["name"] == "PL01 - Small-Town Kindness"
            assert body["variations"][0]["songs_count"] == 2
            # 180 + 200 - 3.0 crossfade = 377.0s
            assert body["variations"][0]["estimated_duration_sec"] == 377.0
            assert body["variations"][1]["name"] == "PL02 - Family Keepsakes"
            assert body["variations"][1]["songs_count"] == 1
            assert body["variations"][1]["tracks"][0]["file_name"] == "5_different_slug_name.mp3"

            # Re-importing the exact same JSON skips both as duplicates.
            resp_dup = client.post(
                f"/api/v1/projects/{pid}/variations/import",
                files={"file": ("county-line-themed-playlists.json", raw, "application/json")},
            )
            assert resp_dup.status_code == 200
            dup_body = resp_dup.json()
            assert dup_body["imported_count"] == 0
            assert dup_body["skipped_duplicate_count"] == 2

            # Malformed JSON returns structured 400 error.
            bad = client.post(
                f"/api/v1/projects/{pid}/variations/import",
                files={"file": ("broken.json", b"{not-json", "application/json")},
            )
            assert bad.status_code == 400
            assert bad.json()["error_code"] == "INVALID_PLAYLIST_JSON"
    finally:
        await dispose_db(engine)
