from engine.catalog_optimizer import recommend_custom_catalog
from engine.models import Box, Item
from engine.packer import (
    _aabbs_overlap,
    pack_into_single_box,
    pack_order_baseline,
    pack_order_optimized,
)
from engine.waste_metrics import compare_packing_batches


def test_single_item_6_axis_rotation() -> None:
    """An item rotated across axes must fit inside a box with matching sorted dimensions."""
    box = Box("B1", "Test Box", length=12.0, width=32.0, height=8.0, max_weight=5.0)
    item = Item("I1", "Long Keyboard", length=30.0, width=10.0, height=5.0, weight=1.0, fragile=False)

    placed, leftover = pack_into_single_box(box, [item], allow_rotation=True)
    assert len(placed) == 1
    assert len(leftover) == 0


def test_fragile_item_enforces_padding() -> None:
    """Fragile items require +2 cm cushioning per axis and must reject exact-zero-margin boxes."""
    tight_box = Box("B1", "Exact Box", length=18.0, width=18.0, height=18.0, max_weight=5.0)
    padded_box = Box("B2", "Padded Box", length=20.0, width=20.0, height=20.0, max_weight=5.0)
    fragile_mug = Item("I1", "Glass Vase", length=18.0, width=18.0, height=18.0, weight=0.8, fragile=True)

    placed_tight, leftover_tight = pack_into_single_box(tight_box, [fragile_mug], fragile_padding_cm=2.0)
    assert len(placed_tight) == 0
    assert len(leftover_tight) == 1

    placed_padded, leftover_padded = pack_into_single_box(padded_box, [fragile_mug], fragile_padding_cm=2.0)
    assert len(placed_padded) == 1
    assert len(leftover_padded) == 0


def test_multi_item_no_overlap_and_within_bounds() -> None:
    """All packed items must stay strictly inside box walls with zero 3D intersection."""
    box = Box("B-M", "Medium Box", length=40.0, width=30.0, height=25.0, max_weight=15.0)
    items = [
        Item("I1", "Book A", 22.0, 15.0, 4.0, 0.9, False),
        Item("I2", "Book B", 22.0, 15.0, 4.0, 0.9, False),
        Item("I3", "Headphones", 18.0, 15.0, 8.0, 0.5, True),
        Item("I4", "Bottle", 8.0, 8.0, 22.0, 0.6, False),
        Item("I5", "Cable Pouch", 14.0, 9.0, 4.0, 0.2, False),
        Item("I6", "Mug", 11.0, 10.0, 10.0, 0.4, True),
    ]

    placed, leftover = pack_into_single_box(box, items, fragile_padding_cm=2.0)
    assert len(leftover) == 0
    assert len(placed) == len(items)

    # Boundary check
    for p in placed:
        assert p.x >= 0.0 and p.y >= 0.0 and p.z >= 0.0
        assert p.x + p.dx <= box.length + 1e-6
        assert p.y + p.dy <= box.width + 1e-6
        assert p.z + p.dz <= box.height + 1e-6

    # Pairwise 3D non-overlap check
    for i in range(len(placed)):
        for j in range(i + 1, len(placed)):
            a, b = placed[i], placed[j]
            assert not _aabbs_overlap(
                a.x, a.y, a.z, a.dx, a.dy, a.dz,
                b.x, b.y, b.z, b.dx, b.dy, b.dz,
            )


def test_weight_limit_splits_order_across_boxes() -> None:
    """Orders exceeding a single box's max_weight must split safely into multiple boxes."""
    catalog = [Box("B1", "Small", length=30.0, width=30.0, height=30.0, max_weight=2.0)]
    heavy_items = [
        Item("I1", "Dumbbell A", 15.0, 10.0, 10.0, 1.5, False),
        Item("I2", "Dumbbell B", 15.0, 10.0, 10.0, 1.5, False),
    ]

    res = pack_order_optimized("ORD-HEAVY", heavy_items, catalog)
    assert res.box_count == 2
    assert len(res.unpacked_items) == 0
    assert all(pb.total_weight <= 2.0 for pb in res.packed_boxes)


def test_waste_metrics_and_catalog_optimizer() -> None:
    """Batch comparison must show positive savings and custom catalog must pack orders cleanly."""
    catalog = [
        Box("XS", "XS", 18, 12, 8, 2.0),
        Box("S", "S", 25, 18, 12, 5.0),
        Box("M", "M", 35, 25, 18, 10.0),
        Box("L", "L", 48, 36, 28, 18.0),
    ]
    orders = {
        "ORD-1": [Item("1", "Book", 20, 14, 3, 0.7, False)],
        "ORD-2": [Item("2", "Mug", 11, 10, 10, 0.4, True)],
        "ORD-3": [Item("3", "Lamp", 24, 14, 12, 0.9, True)],
        "ORD-4": [Item("4", "Hub", 12, 8, 3, 0.2, False)],
    }

    base_res = [pack_order_baseline(oid, its, catalog) for oid, its in orders.items()]
    opt_res = [pack_order_optimized(oid, its, catalog) for oid, its in orders.items()]
    comp = compare_packing_batches(base_res, opt_res)

    assert comp.cardboard_saved_kg > 0.0
    assert comp.void_liters_eliminated > 0.0
    assert comp.co2_saved_kg > 0.0

    cat_result = recommend_custom_catalog(orders, num_boxes=3)
    assert len(cat_result.recommended_boxes) >= 2
    assert cat_result.unpacked_orders == 0