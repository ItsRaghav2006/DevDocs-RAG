"""Rank-based Reciprocal Rank Fusion for heterogeneous retrieval scores."""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any


def reciprocal_rank_fusion(
    rankings: Sequence[Sequence[dict[str, Any]]], rrf_k: int = 60
) -> list[dict[str, Any]]:
    """Fuse ranked lists by chunk ID without comparing their raw scores."""
    if rrf_k <= 0:
        raise ValueError("rrf_k must be greater than zero")
    fused: dict[str, dict[str, Any]] = {}
    first_seen: dict[str, tuple[int, int]] = {}
    for list_index, ranking in enumerate(rankings):
        for rank, result in enumerate(ranking, start=1):
            chunk_id = result.get("chunk_id")
            if not isinstance(chunk_id, str) or not chunk_id:
                raise ValueError("every ranked result must contain a chunk_id")
            if chunk_id not in fused:
                fused[chunk_id] = {**result, "score": 0.0}
                first_seen[chunk_id] = (list_index, rank)
            fused[chunk_id]["score"] += 1.0 / (rrf_k + rank)
    return sorted(
        fused.values(),
        key=lambda item: (-float(item["score"]), first_seen[str(item["chunk_id"])]),
    )
