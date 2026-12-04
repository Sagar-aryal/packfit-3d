from __future__ import annotations
from engine.models import Box, Item, OrderPackResult, PackedBox, PlacedItem

EPS = 1e-6


def get_unique_orientations(l: float, w: float, h: float) -> list[tuple[float, float, float]]:
    """Returns all unique 90-degree 3D orientations (dx, dy, dz) for a cuboid."""
    raw = [
        (l, w, h),
        (l, h, w),
        (w, l, h),
        (w, h, l),
        (h, l, w),
        (h, w, l),
    ]
    unique: list[tuple[float, float, float]] = []
    for dims in raw:
        if dims not in unique:
            unique.append(dims)
    return unique


def _aabbs_overlap(
    x1: float, y1: float, z1: float, dx1: float, dy1: float, dz1: float,
    x2: float, y2: float, z2: float, dx2: float, dy2: float, dz2: float,
) -> bool:
    """Checks if two 3D axis-aligned boxes intersect in space."""
    return (
        x1 < x2 + dx2 - EPS
        and x1 + dx1 > x2 + EPS
        and y1 < y2 + dy2 - EPS
        and y1 + dy1 > y2 + EPS
        and z1 < z2 + dz2 - EPS
        and z1 + dz1 > z2 + EPS
    )


def _can_place(
    box: Box,
    placed: list[PlacedItem],
    x: float,
    y: float,
    z: float,
    dx: float,
    dy: float,
    dz: float,
) -> bool:
    """Verifies that an item stays inside box walls and collides with nothing."""
    if x < -EPS or y < -EPS or z < -EPS:
        return False
    if x + dx > box.length + EPS or y + dy > box.width + EPS or z + dz > box.height + EPS:
        return False

    for p in placed:
        if _aabbs_overlap(x, y, z, dx, dy, dz, p.x, p.y, p.z, p.dx, p.dy, p.dz):
            return False
    return True


def pack_into_single_box(
    box: Box,
    items: list[Item],
    fragile_padding_cm: float = 2.0,
    allow_rotation: bool = True,
) -> tuple[list[PlacedItem], list[Item]]:
    """
    Packs as many items as possible into one box using First-Fit Decreasing
    with 3D Extreme-Point placement.
    Returns (placed_items, leftover_items).
    """
    # Sort largest items first so small items fill leftover gaps cleanly
    sorted_items = sorted(
        items,
        key=lambda it: (it.effective_volume(fragile_padding_cm), max(it.length, it.width, it.height)),
        reverse=True,
    )

    placed: list[PlacedItem] = []
    leftover: list[Item] = []
    extreme_points: list[tuple[float, float, float]] = [(0.0, 0.0, 0.0)]
    current_weight = 0.0

    for item in sorted_items:
        if current_weight + item.weight > box.max_weight + EPS:
            leftover.append(item)
            continue

        eff_l, eff_w, eff_h = item.effective_dims(fragile_padding_cm)
        orientations = (
            get_unique_orientations(eff_l, eff_w, eff_h)
            if allow_rotation
            else [(eff_l, eff_w, eff_h)]
        )

        best_choice: tuple[tuple[float, float, float, float], int, tuple[float, float, float], tuple[float, float, float]] | None = None

        for ep_idx, (ex, ey, ez) in enumerate(extreme_points):
            for dx, dy, dz in orientations:
                if _can_place(box, placed, ex, ey, ez, dx, dy, dz):
                    # Prefer low Z (bottom-up gravity), compact bounding envelope, then corner tightness
                    bounding_vol = (ex + dx) * (ey + dy) * (ez + dz)
                    score = (ez + dz, bounding_vol, ey + dy, ex + dx)
                    if best_choice is None or score < best_choice[0]:
                        best_choice = (score, ep_idx, (ex, ey, ez), (dx, dy, dz))

        if best_choice is None:
            leftover.append(item)
            continue

        _, used_ep_idx, (px, py, pz), (pdx, pdy, pdz) = best_choice
        placed.append(PlacedItem(item=item, x=px, y=py, z=pz, dx=pdx, dy=pdy, dz=pdz))
        current_weight += item.weight

        # Replace used extreme point with 3 new corner anchors around the placed item
        extreme_points.pop(used_ep_idx)
        candidates = [
            (px + pdx, py, pz),
            (px, py + pdy, pz),
            (px, py, pz + pdz),
        ]
        for cx, cy, cz in candidates:
            if cx < box.length - EPS and cy < box.width - EPS and cz < box.height - EPS:
                pt = (round(cx, 4), round(cy, 4), round(cz, 4))
                if pt not in extreme_points:
                    extreme_points.append(pt)

        # Keep lowest, tightest points checked first
        extreme_points.sort(key=lambda p: (p[2], p[1], p[0]))

    return placed, leftover


def pack_order_optimized(
    order_id: str,
    items: list[Item],
    catalog: list[Box],
    fragile_padding_cm: float = 2.0,
) -> OrderPackResult:
    """Finds the smallest box (or minimal box set) that safely holds all order items."""
    sorted_catalog = sorted(catalog, key=lambda b: b.volume)
    remaining = list(items)
    packed_boxes: list[PackedBox] = []
    unpacked_items: list[Item] = []

    while remaining:
        # 1. Try to fit all remaining items into the smallest possible single box
        single_box_fit: PackedBox | None = None
        for box in sorted_catalog:
            placed, leftover = pack_into_single_box(
                box, remaining, fragile_padding_cm=fragile_padding_cm, allow_rotation=True
            )
            if len(leftover) == 0 and len(placed) == len(remaining):
                single_box_fit = PackedBox(box=box, placed_items=placed)
                break

        if single_box_fit is not None:
            packed_boxes.append(single_box_fit)
            remaining = []
            break

        # 2. Multi-box fallback: pick the box that packs the most items with least dead air
        best_multi: tuple[int, float, PackedBox, list[Item]] | None = None
        for box in sorted_catalog:
            placed, leftover = pack_into_single_box(
                box, remaining, fragile_padding_cm=fragile_padding_cm, allow_rotation=True
            )
            if not placed:
                continue
            pb = PackedBox(box=box, placed_items=placed)
            # Maximize count packed (negative for min-sort), then minimize void volume
            key = (-len(placed), pb.void_volume)
            if best_multi is None or key < (best_multi[0], best_multi[1]):
                best_multi = (key[0], key[1], pb, leftover)

        if best_multi is None:
            # Remaining item(s) exceed every box in the catalog
            unpacked_items.extend(remaining)
            break

        packed_boxes.append(best_multi[2])
        remaining = best_multi[3]

    return OrderPackResult(
        order_id=order_id,
        packed_boxes=packed_boxes,
        unpacked_items=unpacked_items,
    )


def pack_order_baseline(
    order_id: str,
    items: list[Item],
    catalog: list[Box],
    fragile_padding_cm: float = 2.0,
) -> OrderPackResult:
    """
    Simulates traditional warehouse packing: workers do not optimize 3D
    rotations and grab a box 2 catalog sizes larger than the true tight fit.
    """
    sorted_catalog = sorted(catalog, key=lambda b: b.volume)
    opt_result = pack_order_optimized(order_id, items, sorted_catalog, fragile_padding_cm)

    if not opt_result.packed_boxes or opt_result.unpacked_items:
        return opt_result

    # If the order fits in one box, simulate standard warehouse over-boxing (+2 sizes up)
    if len(opt_result.packed_boxes) == 1:
        opt_box = opt_result.packed_boxes[0].box
        idx = next((i for i, b in enumerate(sorted_catalog) if b.box_id == opt_box.box_id), 0)
        oversized_idx = min(len(sorted_catalog) - 1, idx + 2)
        baseline_box = sorted_catalog[oversized_idx]
        placed, leftover = pack_into_single_box(
            baseline_box, items, fragile_padding_cm=fragile_padding_cm, allow_rotation=False
        )
        if not leftover:
            return OrderPackResult(
                order_id=order_id,
                packed_boxes=[PackedBox(box=baseline_box, placed_items=placed)],
            )

    return opt_result