from __future__ import annotations
from dataclasses import dataclass
import pandas as pd
from engine.models import OrderPackResult

# Transparent, citable physical & lifecycle factors
CORRUGATED_GSM_KG_PER_M2 = 0.55       # Single-wall 200# ECT corrugated board (~550 g/m²)
CARDBOARD_CO2_KG_PER_KG = 0.94        # Cradle-to-gate corrugated cardboard emission factor
VOID_FILL_COVERAGE_RATIO = 0.65       # ~65% of empty box volume gets stuffed with dunnage
PLASTIC_FILLER_KG_PER_LITER = 0.012   # LDPE air pillows (~12 g per liter of void fill)
PLASTIC_FILLER_CO2_KG_PER_KG = 2.10   # Virgin LDPE film extrusion emission factor


@dataclass(frozen=True)
class BatchWasteSummary:
    """Aggregated physical waste and EU compliance metrics across a batch of orders."""
    orders_analyzed: int
    total_boxes_used: int
    total_cardboard_m2: float
    total_cardboard_kg: float
    total_void_liters: float
    plastic_filler_liters: float
    plastic_filler_kg: float
    total_co2_kg: float
    avg_void_ratio: float
    eu_compliant_orders: int
    eu_compliance_rate: float


@dataclass(frozen=True)
class WasteComparison:
    """Before-vs-After environmental impact comparison between two packing runs."""
    baseline: BatchWasteSummary
    optimized: BatchWasteSummary
    cardboard_saved_kg: float
    cardboard_reduction_pct: float
    void_liters_eliminated: float
    plastic_filler_saved_liters: float
    plastic_filler_saved_kg: float
    co2_saved_kg: float
    void_ratio_drop_pct_pts: float
    eu_compliance_gain_pct_pts: float

    def scale_annual(self, annual_orders: int) -> dict[str, float]:
        """Projects savings from the sample batch size up to annual warehouse volume."""
        if self.baseline.orders_analyzed <= 0:
            return {
                "cardboard_saved_kg": 0.0,
                "plastic_filler_saved_liters": 0.0,
                "plastic_filler_saved_kg": 0.0,
                "co2_saved_kg": 0.0,
                "boxes_saved": 0.0,
            }
        factor = annual_orders / self.baseline.orders_analyzed
        boxes_diff = max(0, self.baseline.total_boxes_used - self.optimized.total_boxes_used)
        return {
            "cardboard_saved_kg": self.cardboard_saved_kg * factor,
            "plastic_filler_saved_liters": self.plastic_filler_saved_liters * factor,
            "plastic_filler_saved_kg": self.plastic_filler_saved_kg * factor,
            "co2_saved_kg": self.co2_saved_kg * factor,
            "boxes_saved": boxes_diff * factor,
        }


def summarize_results(results: list[OrderPackResult]) -> BatchWasteSummary:
    """Computes total cardboard, void-fill, CO2, and EU 40%-cap compliance for a batch."""
    valid = [r for r in results if r.box_count > 0]
    n = len(valid)
    if n == 0:
        return BatchWasteSummary(0, 0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0.0, 0, 0.0)

    total_boxes = sum(r.box_count for r in valid)
    cardboard_m2 = sum(r.total_cardboard_m2 for r in valid)
    cardboard_kg = cardboard_m2 * CORRUGATED_GSM_KG_PER_M2

    void_liters = sum(r.total_void_volume for r in valid) / 1000.0
    filler_liters = void_liters * VOID_FILL_COVERAGE_RATIO
    filler_kg = filler_liters * PLASTIC_FILLER_KG_PER_LITER

    total_co2 = (
        cardboard_kg * CARDBOARD_CO2_KG_PER_KG
        + filler_kg * PLASTIC_FILLER_CO2_KG_PER_KG
    )

    avg_void = sum(r.overall_void_ratio for r in valid) / n
    compliant_count = sum(1 for r in valid if r.all_boxes_eu_compliant)
    compliance_rate = compliant_count / n

    return BatchWasteSummary(
        orders_analyzed=n,
        total_boxes_used=total_boxes,
        total_cardboard_m2=cardboard_m2,
        total_cardboard_kg=cardboard_kg,
        total_void_liters=void_liters,
        plastic_filler_liters=filler_liters,
        plastic_filler_kg=filler_kg,
        total_co2_kg=total_co2,
        avg_void_ratio=avg_void,
        eu_compliant_orders=compliant_count,
        eu_compliance_rate=compliance_rate,
    )


def compare_packing_batches(
    baseline_results: list[OrderPackResult],
    optimized_results: list[OrderPackResult],
) -> WasteComparison:
    """Compares baseline warehouse packing against PackFit 3D optimized packing."""
    base = summarize_results(baseline_results)
    opt = summarize_results(optimized_results)

    cb_saved = max(0.0, base.total_cardboard_kg - opt.total_cardboard_kg)
    cb_pct = (cb_saved / base.total_cardboard_kg * 100.0) if base.total_cardboard_kg > 0 else 0.0

    void_elim = max(0.0, base.total_void_liters - opt.total_void_liters)
    filler_l_saved = max(0.0, base.plastic_filler_liters - opt.plastic_filler_liters)
    filler_kg_saved = max(0.0, base.plastic_filler_kg - opt.plastic_filler_kg)
    co2_saved = max(0.0, base.total_co2_kg - opt.total_co2_kg)

    void_drop_pts = (base.avg_void_ratio - opt.avg_void_ratio) * 100.0
    compliance_gain_pts = (opt.eu_compliance_rate - base.eu_compliance_rate) * 100.0

    return WasteComparison(
        baseline=base,
        optimized=opt,
        cardboard_saved_kg=cb_saved,
        cardboard_reduction_pct=cb_pct,
        void_liters_eliminated=void_elim,
        plastic_filler_saved_liters=filler_l_saved,
        plastic_filler_saved_kg=filler_kg_saved,
        co2_saved_kg=co2_saved,
        void_ratio_drop_pct_pts=void_drop_pts,
        eu_compliance_gain_pct_pts=compliance_gain_pts,
    )


def build_order_comparison_df(
    baseline_results: list[OrderPackResult],
    optimized_results: list[OrderPackResult],
) -> pd.DataFrame:
    """Builds a clean per-order DataFrame for interactive tables, charts, and CSV export."""
    opt_map = {r.order_id: r for r in optimized_results}
    rows: list[dict[str, object]] = []

    for b_res in baseline_results:
        o_res = opt_map.get(b_res.order_id)
        if o_res is None or b_res.box_count == 0 or o_res.box_count == 0:
            continue

        b_names = " + ".join(pb.box.name for pb in b_res.packed_boxes)
        o_names = " + ".join(pb.box.name for pb in o_res.packed_boxes)
        cb_saved_g = max(0.0, (b_res.total_cardboard_m2 - o_res.total_cardboard_m2) * CORRUGATED_GSM_KG_PER_M2 * 1000.0)
        void_saved_l = max(0.0, (b_res.total_void_volume - o_res.total_void_volume) / 1000.0)

        rows.append(
            {
                "order_id": b_res.order_id,
                "baseline_box": b_names,
                "optimized_box": o_names,
                "baseline_void_pct": round(b_res.overall_void_ratio * 100.0, 1),
                "optimized_void_pct": round(o_res.overall_void_ratio * 100.0, 1),
                "void_reduced_pct_pts": round((b_res.overall_void_ratio - o_res.overall_void_ratio) * 100.0, 1),
                "cardboard_saved_g": round(cb_saved_g, 1),
                "void_saved_liters": round(void_saved_l, 2),
                "baseline_eu_pass": b_res.all_boxes_eu_compliant,
                "optimized_eu_pass": o_res.all_boxes_eu_compliant,
            }
        )

    return pd.DataFrame(rows)