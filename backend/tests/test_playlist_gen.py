"""Unit tests for Task T3.1 (Dual-Mode Playlist Variation Generator)."""

from __future__ import annotations

import math

import pytest

from app.core.playlist_gen import (
    TrackCandidate,
    compute_permutation_capacity,
    compute_sequence_hash,
    estimate_playlist_duration,
    generate_playlist_variations,
    unrank_k_permutation,
)
from app.main import AppError


def _make_tracks(count: int, duration_sec: float = 180.0) -> list[TrackCandidate]:
    return [
        TrackCandidate(id=f"track_{idx:03d}", duration_sec=duration_sec + idx)
        for idx in range(1, count + 1)
    ]


def test_lehmer_unrank_bijection_covers_entire_space() -> None:
    items = ["A", "B", "C", "D", "E"]
    k = 3
    capacity = compute_permutation_capacity(len(items), k)
    assert capacity == 60

    generated_tuples = {
        tuple(unrank_k_permutation(items, k, rank)) for rank in range(capacity)
    }
    assert len(generated_tuples) == 60
    for seq in generated_tuples:
        assert len(seq) == k
        assert len(set(seq)) == k

    with pytest.raises(ValueError):
        unrank_k_permutation(items, k, -1)
    with pytest.raises(ValueError):
        unrank_k_permutation(items, k, capacity)


def test_sparse_mode_150_plus_variations_zero_duplicates_and_reproducible_seed() -> None:
    tracks = _make_tracks(12)  # P(12, 6) = 665,280
    batch_1 = generate_playlist_variations(
        tracks=tracks,
        songs_per_playlist=6,
        variation_count=150,
        crossfade_sec=3.0,
        seed=42,
    )
    assert len(batch_1) == 150
    assert all(v.sampling_mode == "sparse" for v in batch_1)

    hashes_1 = {v.sequence_hash for v in batch_1}
    sequences_1 = {v.track_ids for v in batch_1}
    assert len(hashes_1) == 150
    assert len(sequences_1) == 150

    # Same seed reproduces identical sequence order
    batch_1_repeat = generate_playlist_variations(
        tracks=tracks,
        songs_per_playlist=6,
        variation_count=150,
        crossfade_sec=3.0,
        seed=42,
    )
    assert [v.sequence_hash for v in batch_1_repeat] == [v.sequence_hash for v in batch_1]

    # Second batch of 120 variations against existing_hashes -> 270 total unique variations
    batch_2 = generate_playlist_variations(
        tracks=tracks,
        songs_per_playlist=6,
        variation_count=120,
        existing_hashes=hashes_1,
        crossfade_sec=3.0,
        seed=99,
    )
    assert len(batch_2) == 120
    hashes_2 = {v.sequence_hash for v in batch_2}
    assert len(hashes_2) == 120
    assert hashes_1.isdisjoint(hashes_2)


def test_dense_mode_exhausts_full_space_including_final_slot_without_infinite_loop() -> None:
    # P(4, 3) = 24 total permutations
    tracks_4 = _make_tracks(4)
    total_cap = math.perm(4, 3)
    assert total_cap == 24

    # Step 1: 10 variations -> (0 + 10)/24 < 0.5 (sparse)
    part_a = generate_playlist_variations(
        tracks=tracks_4,
        songs_per_playlist=3,
        variation_count=10,
        seed=7,
    )
    assert len(part_a) == 10
    assert all(v.sampling_mode == "sparse" for v in part_a)
    used: set[str] = {v.sequence_hash for v in part_a}

    # Step 2: 13 more variations -> (10 + 13)/24 = 23/24 >= 0.5 (dense)
    part_b = generate_playlist_variations(
        tracks=tracks_4,
        songs_per_playlist=3,
        variation_count=13,
        existing_hashes=used,
        seed=8,
    )
    assert len(part_b) == 13
    assert all(v.sampling_mode == "dense" for v in part_b)
    for v in part_b:
        assert v.sequence_hash not in used
        used.add(v.sequence_hash)
    assert len(used) == 23

    # Step 3: Find the single last remaining permutation (24th of 24) -> instant termination
    part_c = generate_playlist_variations(
        tracks=tracks_4,
        songs_per_playlist=3,
        variation_count=1,
        existing_hashes=used,
        seed=9,
    )
    assert len(part_c) == 1
    assert part_c[0].sampling_mode == "dense"
    assert part_c[0].sequence_hash not in used
    used.add(part_c[0].sequence_hash)
    assert len(used) == 24

    # Also verify 120 variations in one dense batch for P(5, 4) = 120
    tracks_5 = _make_tracks(5)
    all_120 = generate_playlist_variations(
        tracks=tracks_5,
        songs_per_playlist=4,
        variation_count=120,
        seed=123,
    )
    assert len(all_120) == 120
    assert len({v.sequence_hash for v in all_120}) == 120
    assert all(v.sampling_mode == "dense" for v in all_120)


def test_capacity_overflow_and_input_validation_errors() -> None:
    tracks_4 = _make_tracks(4)  # P(4, 3) = 24
    existing_20 = {compute_sequence_hash([f"h{i}"]) for i in range(20)}

    # E = 20, M = 5 -> 25 > 24 -> INSUFFICIENT_PERMUTATION_CAPACITY with remaining_capacity = 4
    with pytest.raises(AppError) as cap_exc:
        generate_playlist_variations(
            tracks=tracks_4,
            songs_per_playlist=3,
            variation_count=5,
            existing_hashes=existing_20,
        )
    assert cap_exc.value.error_code == "INSUFFICIENT_PERMUTATION_CAPACITY"
    assert cap_exc.value.status_code == 409
    assert cap_exc.value.details["total_capacity"] == 24
    assert cap_exc.value.details["existing_count"] == 20
    assert cap_exc.value.details["remaining_capacity"] == 4
    assert cap_exc.value.details["requested_count"] == 5

    # Empty track pool
    with pytest.raises(AppError) as empty_exc:
        generate_playlist_variations(tracks=[], songs_per_playlist=1, variation_count=1)
    assert empty_exc.value.error_code == "NO_AUDIO_TRACKS_AVAILABLE"

    # K > N
    with pytest.raises(AppError) as k_exc:
        generate_playlist_variations(tracks=tracks_4, songs_per_playlist=5, variation_count=1)
    assert k_exc.value.error_code == "INVALID_SONGS_PER_PLAYLIST"

    # M < 1
    with pytest.raises(AppError) as m_exc:
        generate_playlist_variations(tracks=tracks_4, songs_per_playlist=2, variation_count=0)
    assert m_exc.value.error_code == "INVALID_VARIATION_COUNT"


def test_estimate_playlist_duration_with_safe_crossfade_clamping() -> None:
    # Two normal 100s tracks with 5s crossfade -> 100 + 100 - 5 = 195s
    assert estimate_playlist_duration([100.0, 100.0], crossfade_sec=5.0) == 195.0

    # Short 4.0s track followed by 100.0s track with requested 10.0s crossfade:
    # clamped C_0 = min(10.0, max(0, 4.0/2 - 0.1)) = 1.9s -> 4.0 + 100.0 - 1.9 = 102.1s
    assert estimate_playlist_duration([4.0, 100.0], crossfade_sec=10.0) == pytest.approx(102.1)
