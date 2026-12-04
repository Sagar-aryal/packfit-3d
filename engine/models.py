from __future__ import annotations
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Item:
    """Represents a single product in a customer order."""
    item_id: str
    name: str
    length: float  # cm
    width: float   # cm
    height: float  # cm
    weight: float  # kg
    fragile: bool = False

    @property
    def raw_volume(self) -> float:
        return self.length * self.width * self.height

    def effective_dims(self, fragile_padding_cm: float = 2.0) -> tuple[float, float, float]:
        """Adds protective cushioning allowance if the item is fragile."""
        pad = fragile_padding_cm if self.fragile else 0.0
        return (self.length + pad, self.width + pad, self.height + pad)

    def effective_volume(self, fragile_padding_cm: float = 2.0) -> float:
        l, w, h = self.effective_dims(fragile_padding_cm)
        return l * w * h


@dataclass(frozen=True)
class Box:
    """Represents an available corrugated shipping carton."""
    box_id: str
    name: str
    length: float      # cm
    width: float       # cm
    height: float      # cm
    max_weight: float  # kg

    @property
    def volume(self) -> float:
        return self.length * self.width * self.height

    @property
    def cardboard_area_m2(self) -> float:
        """
        Outer surface area in square meters, including a 15% allowance
        for overlapping top/bottom flaps and glue tabs.
        """
        raw_cm2 = 2.0 * (
            self.length * self.width
            + self.length * self.height
            + self.width * self.height
        )
        return (raw_cm2 * 1.15) / 10_000.0


@dataclass
class PlacedItem:
    """An item placed at exact 3D coordinates inside a box."""
    item: Item
    x: float
    y: float
    z: float
    dx: float  # dimension along X axis after rotation + padding
    dy: float  # dimension along Y axis after rotation + padding
    dz: float  # dimension along Z axis after rotation + padding


@dataclass
class PackedBox:
    """A single shipping box filled with placed items."""
    box: Box
    placed_items: list[PlacedItem] = field(default_factory=list)

    @property
    def items_raw_volume(self) -> float:
        return sum(p.item.raw_volume for p in self.placed_items)

    @property
    def total_weight(self) -> float:
        return sum(p.item.weight for p in self.placed_items)

    @property
    def void_volume(self) -> float:
        return max(0.0, self.box.volume - self.items_raw_volume)

    @property
    def void_ratio(self) -> float:
        if self.box.volume <= 0:
            return 0.0
        return self.void_volume / self.box.volume

    @property
    def eu_compliant(self) -> bool:
        """EU Packaging Regulation caps empty shipping space at 40%."""
        return self.void_ratio <= 0.40


@dataclass
class OrderPackResult:
    """Complete packing outcome for one customer order."""
    order_id: str
    packed_boxes: list[PackedBox] = field(default_factory=list)
    unpacked_items: list[Item] = field(default_factory=list)

    @property
    def box_count(self) -> int:
        return len(self.packed_boxes)

    @property
    def total_box_volume(self) -> float:
        return sum(pb.box.volume for pb in self.packed_boxes)

    @property
    def total_items_volume(self) -> float:
        return sum(pb.items_raw_volume for pb in self.packed_boxes)

    @property
    def total_void_volume(self) -> float:
        return sum(pb.void_volume for pb in self.packed_boxes)

    @property
    def overall_void_ratio(self) -> float:
        if self.total_box_volume <= 0:
            return 0.0
        return self.total_void_volume / self.total_box_volume

    @property
    def total_cardboard_m2(self) -> float:
        return sum(pb.box.cardboard_area_m2 for pb in self.packed_boxes)

    @property
    def all_boxes_eu_compliant(self) -> bool:
        return len(self.packed_boxes) > 0 and all(pb.eu_compliant for pb in self.packed_boxes)