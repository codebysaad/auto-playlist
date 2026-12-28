"""Deterministic non-duplicate Dual-Mode Playlist Variation Generator (Sparse + Lehmer Dense)."""

from __future__ import annotations

import hashlib
import json
import math
import random
from collections.abc import Iterator, Sequence
from collections.abc import Set as AbstractSet
from dataclasses import dataclass
from typing import Literal, TypeVar

T = TypeVar("T")
SamplingMode = Literal["sparse", "dense"]

_DENSE_SHUFFLE_THRESHOLD = 200_000


@dataclass(frozen=True, slots=True)
class TrackCandidate:
    """Minimal immutable audio track descriptor used for permutation planning."""

    id: str
    duration_sec: float = 0.0


@dataclass(frozen=True, slots=True)
class GeneratedVariation:
    """A newly generated non-duplicate ordered track sequence."""

    track_ids: tuple[str, ...]
    sequence_hash: str
    estimated_duration_sec: float
    sampling_mode: SamplingMode


def compute_permutation_capacity(total_tracks: int, songs_per_playlist: int) -> int:
    """Compute ordered k-permutation count P(N, K) = N! / (N - K)!."""
    if total_tracks < 0 or songs_per_playlist < 0 or songs_per_playlist > total_tracks:
        return 0
    return math.perm(total_tracks, songs_per_playlist)


def compute_sequence_hash(track_ids: Sequence[str]) -> str:
    """Compute canonical SHA-256 hex signature of an ordered list of track IDs."""
    canonical_json = json.dumps(list(track_ids), separators=(",", ":"), ensure_ascii=False)
    return hashlib.sha256(canonical_json.encode("utf-8")).hexdigest()


def clamp_transition_crossfade(
    requested_crossfade_sec: float,
    dur_a_sec: float,
    dur_b_sec: float,
) -> float:
    """Clamp crossfade duration safely per ALGORITHMS.md Section 2.2."""
    if requested_crossfade_sec <= 0.0:
        return 0.0
    shortest = min(max(0.0, dur_a_sec), max(0.0, dur_b_sec))
    max_safe = max(0.0, (shortest / 2.0) - 0.1)
    return min(requested_crossfade_sec, max_safe)


def estimate_playlist_duration(
    durations_sec: Sequence[float],
    crossfade_sec: float = 0.0,
) -> float:
    """Compute precise post-crossfade master audio duration per ALGORITHMS.md Section 2.3."""
    if not durations_sec:
        return 0.0
    clean_durations = [max(0.0, float(d)) for d in durations_sec]
    total_raw = sum(clean_durations)
    if len(clean_durations) < 2 or crossfade_sec <= 0.0:
        return round(total_raw, 4)

    overlap_sum = 0.0
    for idx in range(len(clean_durations) - 1):
        overlap_sum += clamp_transition_crossfade(
            crossfade_sec,
            clean_durations[idx],
            clean_durations[idx + 1],
        )
    return round(max(0.0, total_raw - overlap_sum), 4)


def unrank_k_permutation(items: Sequence[T], k: int, rank: int) -> list[T]:
    """Bijectively map ``0 <= rank < P(N, K)`` to a unique k-permutation via Lehmer code."""
    n = len(items)
    if k < 0 or k > n:
        raise ValueError(f"k={k} berada di luar rentang valid [0, {n}].")
    capacity = math.perm(n, k)
    if rank < 0 or rank >= capacity:
        raise ValueError(f"rank={rank} berada di luar rentang [0, {capacity - 1}].")

    pool = list(items)
    chosen: list[T] = []
    remaining_rank = rank

    for i in range(k):
        tail_block = math.perm(n - 1 - i, k - 1 - i)
        digit, remaining_rank = divmod(remaining_rank, tail_block)
        chosen.append(pool.pop(digit))

    return chosen


def _iter_randomized_ranks(total_capacity: int, rng: random.Random) -> Iterator[int]:
    """Yield every rank in ``[0, total_capacity - 1]`` exactly once without replacement."""
    if total_capacity <= _DENSE_SHUFFLE_THRESHOLD:
        ranks = list(range(total_capacity))
        rng.shuffle(ranks)
        yield from ranks
        return

    # O(1)-memory full-period coprime affine traversal for very large capacities.
    start = rng.randrange(total_capacity)
    step = rng.randrange(1, total_capacity)
    while math.gcd(step, total_capacity) != 1:
        step = (step + 1) % total_capacity
        if step == 0:
            step = 1

    current = start
    for _ in range(total_capacity):
        yield current
        current = (current + step) % total_capacity


def generate_playlist_variations(
    tracks: Sequence[TrackCandidate],
    songs_per_playlist: int,
    variation_count: int,
    existing_hashes: AbstractSet[str] = frozenset(),
    existing_space_count: int | None = None,
    crossfade_sec: float = 0.0,
    seed: int | None = None,
) -> list[GeneratedVariation]:
    """Generate ``variation_count`` unique non-duplicate ordered track sequences.

    Uses Mode A (Fisher-Yates partial sample) when target density ``(E + M) / P(N, K) < 0.5``,
    and switches automatically to Mode B (Lehmer k-permutation unranking over randomized
    unused ranks) in dense spaces to guarantee finite O(M * K) termination.
    """
    from app.main import AppError

    n = len(tracks)
    if n == 0:
        raise AppError(
            error_code="NO_AUDIO_TRACKS_AVAILABLE",
            message="Project belum memiliki file audio hasil scan.",
            status_code=400,
        )

    unique_ids = {t.id for t in tracks}
    if len(unique_ids) != n:
        raise AppError(
            error_code="DUPLICATE_INPUT_TRACKS",
            message="Daftar track input mengandung ID duplikat.",
            status_code=400,
        )

    k = int(songs_per_playlist)
    if k < 1 or k > n:
        raise AppError(
            error_code="INVALID_SONGS_PER_PLAYLIST",
            message=f"Jumlah lagu per playlist harus di antara 1 hingga {n}.",
            status_code=400,
            details={"songs_per_playlist": k, "available_tracks": n},
        )

    m = int(variation_count)
    if m < 1:
        raise AppError(
            error_code="INVALID_VARIATION_COUNT",
            message="Jumlah variasi yang diminta minimal 1.",
            status_code=400,
            details={"variation_count": m},
        )

    total_capacity = compute_permutation_capacity(n, k)
    occupied_count = (
        int(existing_space_count)
        if existing_space_count is not None
        else len(existing_hashes)
    )
    remaining_capacity = max(0, total_capacity - occupied_count)

    if occupied_count + m > total_capacity:
        raise AppError(
            error_code="INSUFFICIENT_PERMUTATION_CAPACITY",
            message=(
                f"Kapasitas kombinasi urutan tidak mencukupi: meminta {m} variasi baru, "
                f"tetapi sisa kombinasi unik hanya {remaining_capacity} dari total {total_capacity}."
            ),
            status_code=409,
            details={
                "available_tracks": n,
                "songs_per_playlist": k,
                "total_capacity": total_capacity,
                "existing_count": occupied_count,
                "remaining_capacity": remaining_capacity,
                "requested_count": m,
            },
        )

    rng = random.Random(seed)
    seen_hashes: set[str] = set(existing_hashes)
    results: list[GeneratedVariation] = []

    use_sparse = ((occupied_count + m) * 2) < total_capacity

    if use_sparse:
        max_attempts_before_fallback = max(256, m * 32)
        attempts = 0
        while len(results) < m and attempts < max_attempts_before_fallback:
            attempts += 1
            sampled = rng.sample(tracks, k)
            t_ids = tuple(t.id for t in sampled)
            seq_hash = compute_sequence_hash(t_ids)
            if seq_hash in seen_hashes:
                continue
            seen_hashes.add(seq_hash)
            est_dur = estimate_playlist_duration(
                [t.duration_sec for t in sampled],
                crossfade_sec=crossfade_sec,
            )
            results.append(
                GeneratedVariation(
                    track_ids=t_ids,
                    sequence_hash=seq_hash,
                    estimated_duration_sec=est_dur,
                    sampling_mode="sparse",
                )
            )

    # Mode B (Dense Space — or deterministic fallback if sparse hit an unusual collision streak)
    if len(results) < m:
        for rank in _iter_randomized_ranks(total_capacity, rng):
            candidate_tracks = unrank_k_permutation(tracks, k, rank)
            t_ids = tuple(t.id for t in candidate_tracks)
            seq_hash = compute_sequence_hash(t_ids)
            if seq_hash in seen_hashes:
                continue
            seen_hashes.add(seq_hash)
            est_dur = estimate_playlist_duration(
                [t.duration_sec for t in candidate_tracks],
                crossfade_sec=crossfade_sec,
            )
            results.append(
                GeneratedVariation(
                    track_ids=t_ids,
                    sequence_hash=seq_hash,
                    estimated_duration_sec=est_dur,
                    sampling_mode="dense",
                )
            )
            if len(results) >= m:
                break

    if len(results) < m:
        # Defensive guard when existing_hashes carried more collisions than occupied_count reported.
        raise AppError(
            error_code="INSUFFICIENT_PERMUTATION_CAPACITY",
            message="Ruang permutasi unik telah habis terpakai.",
            status_code=409,
            details={
                "total_capacity": total_capacity,
                "generated_before_exhaustion": len(results),
                "requested_count": m,
            },
        )

    return results
