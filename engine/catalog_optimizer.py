from __future__ import annotations
from dataclasses import dataclass
import numpy as np
from engine.models import Box, Item, OrderPackResult
from engine.packer import pack_order_optimized
from engine.waste_metrics import BatchWasteSummary, summarize_results


@dataclass(frozen=True)
class CatalogOptimizationResult:
    """Output from analyzing historical orders to recommend K custom box sizes."""
    recommended_boxes: list[Box]
    packed_results: list[OrderPackResult]
    summary: BatchWasteSummary
    unpacked_orders: int


def _estimate_order_envelope(items: list[Item], fragile_padding_cm: float = 2.0) -> tuple[float, float, float, float]:
    """
    Computes a canonical sorted bounding envelope (L >= W >= H) and total weight
    for an order so similar-shaped orders cluster together cleanly.
    """
    sorted_dims = [
        sorted(it.effective_dims(fragile_padding_cm), reverse=True)
        for it in items
    ]
    total_weight = sum(it.weight for it in items)

    if len(sorted_dims) == 1:
        l, w, h = sorted_dims[0]
        return float(l), float(w), float(h), float(total_weight)

    # Sort items largest-footprint first and stack along the shortest axis
    sorted_dims.sort(key=lambda d: d[0] * d[1], reverse=True)
    max_l = max(d[0] for d in sorted_dims)
    max_w = max(d[1] for d in sorted_dims)
    stacked_h = sum(d[2] for d in sorted_dims)

    # Re-sort into canonical (L >= W >= H)
    canon = sorted([max_l, max_w, stacked_h], reverse=True)
    return float(canon[0]), float(canon[1]), float(canon[2]), float(total_weight)


def _kmeans_deterministic(points: np.ndarray, k: int, seed: int = 42, max_iter: int = 40) -> np.ndarray:
    """Lightweight deterministic K-Means clustering in pure NumPy (no heavy ML dependency)."""
    n = points.shape[0]
    if k >= n:
        return np.arange(n)

    rng = np.random.default_rng(seed)
    # K-Means++ style farthest-first initialization
    centers = np.empty((k, points.shape[1]), dtype=float)
    first_idx = int(rng.integers(0, n))
    centers[0] = points[first_idx]

    for c in range(1, k):
        dist_sq = np.min(((points[:, None, :] - centers[None, :c, :]) ** 2).sum(axis=2), axis=1)
        probs_sum = dist_sq.sum()
        if probs_sum <= 1e-12:
            centers[c] = points[int(rng.integers(0, n))]
        else:
            probs = dist_sq / probs_sum
            centers[c] = points[int(rng.choice(n, p=probs))]

    labels = np.zeros(n, dtype=int)
    for _ in range(max_iter):
        dists = ((points[:, None, :] - centers[None, :, :]) ** 2).sum(axis=2)
        new_labels = np.argmin(dists, axis=1)
        if np.array_equal(new_labels, labels):
            break
        labels = new_labels
        for j in range(k):
            mask = labels == j
            if np.any(mask):
                centers[j] = points[mask].mean(axis=0)

    return labels


def recommend_custom_catalog(
    orders: dict[str, list[Item]],
    num_boxes: int = 5,
    fragile_padding_cm: float = 2.0,
) -> CatalogOptimizationResult:
    """
    Analyzes all customer orders, clusters their 3D bounding envelopes into
    `num_boxes` tailored carton sizes, and evaluates waste savings on the batch.
    """
    valid_orders = {oid: its for oid, its in orders.items() if its}
    if not valid_orders:
        empty_summary = BatchWasteSummary(0, 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0, 0.0)
        return CatalogOptimizationResult([], [], empty_summary, 0)

    k = max(2, min(int(num_boxes), 12))
    envelopes = np.array(
        [_estimate_order_envelope(its, fragile_padding_cm) for its in valid_orders.values()],
        dtype=float,
    )
    dims = envelopes[:, :3]
    weights = envelopes[:, 3]

    # Cluster into k - 1 tight target sizes; reserve slot k for a high-capacity catch-all box
    cluster_count = max(1, k - 1)
    scale = np.maximum(dims.max(axis=0), 1.0)
    norm_dims = dims / scale
    labels = _kmeans_deterministic(norm_dims, cluster_count, seed=42)

    raw_specs: list[tuple[float, float, float, float]] = []
    for cid in range(cluster_count):
        mask = labels == cid
        if not np.any(mask):
            continue
        cluster_dims = dims[mask]
        cluster_wts = weights[mask]
        # 85th percentile + 1.0 cm margin balances tight fit with high single-box coverage
        p85 = np.percentile(cluster_dims, 85, axis=0) + 1.0
        l, w, h = sorted([round(float(x), 1) for x in p85], reverse=True)
        max_wt = max(4.0, round(float(np.percentile(cluster_wts, 95)) * 1.25, 1))
        raw_specs.append((l, w, h, max_wt))

    # Catch-all largest carton sized to the 98th percentile envelope so multi-item orders fit cleanly
    p98 = np.percentile(dims, 98, axis=0) + 2.0
    cat_l, cat_w, cat_h = sorted([round(float(x), 1) for x in p98], reverse=True)
    cat_wt = max(15.0, round(float(weights.max()) * 1.3, 1))
    raw_specs.append((cat_l, cat_w, cat_h, cat_wt))

    # Deduplicate and sort smallest-to-largest by volume
    unique_specs: list[tuple[float, float, float, float]] = []
    seen_dims: set[tuple[float, float, float]] = set()
    for l, w, h, wt in sorted(raw_specs, key=lambda s: s[0] * s[1] * s[2]):
        key = (l, w, h)
        if key not in seen_dims:
            seen_dims.add(key)
            unique_specs.append((l, w, h, wt))

    custom_boxes = [
        Box(
            box_id=f"OPT-{idx + 1:02d}",
            name=f"Custom #{idx + 1} ({int(round(l))}x{int(round(w))}x{int(round(h))} cm)",
            length=l,
            width=w,
            height=h,
            max_weight=wt,
        )
        for idx, (l, w, h, wt) in enumerate(unique_specs)
    ]

    packed_results = [
        pack_order_optimized(oid, its, custom_boxes, fragile_padding_cm=fragile_padding_cm)
        for oid, its in valid_orders.items()
    ]
    unpacked_count = sum(1 for r in packed_results if len(r.unpacked_items) > 0)
    summary = summarize_results(packed_results)

    return CatalogOptimizationResult(
        recommended_boxes=custom_boxes,
        packed_results=packed_results,
        summary=summary,
        unpacked_orders=unpacked_count,
    )