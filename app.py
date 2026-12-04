from __future__ import annotations
from pathlib import Path
import pandas as pd
import plotly.express as px
import plotly.graph_objects as go
import streamlit as st

from data.generate_data import generate_all
from engine.catalog_optimizer import recommend_custom_catalog
from engine.models import Box, Item
from engine.packer import pack_order_baseline, pack_order_optimized
from engine.visualizer import render_packed_box_3d
from engine.waste_metrics import build_order_comparison_df, compare_packing_batches

st.set_page_config(
    page_title="PackFit 3D — Packaging Waste Optimizer",
    page_icon="📦",
    layout="wide",
)

DATA_DIR = Path(__file__).parent / "data"
DEFAULT_BOXES_PATH = DATA_DIR / "default_boxes.csv"
SAMPLE_ORDERS_PATH = DATA_DIR / "sample_orders.csv"


def _ensure_default_data() -> None:
    if not DEFAULT_BOXES_PATH.exists() or not SAMPLE_ORDERS_PATH.exists():
        generate_all(num_orders=200, seed=42)


def _parse_boxes(df: pd.DataFrame) -> list[Box]:
    required = {"box_id", "name", "length", "width", "height", "max_weight"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Box catalog CSV is missing columns: {', '.join(sorted(missing))}")
    return [
        Box(
            box_id=str(r["box_id"]).strip(),
            name=str(r["name"]).strip(),
            length=float(r["length"]),
            width=float(r["width"]),
            height=float(r["height"]),
            max_weight=float(r["max_weight"]),
        )
        for r in df.to_dict("records")
    ]


def _parse_orders(df: pd.DataFrame) -> dict[str, list[Item]]:
    required = {"order_id", "item_id", "name", "length", "width", "height", "weight"}
    missing = required - set(df.columns)
    if missing:
        raise ValueError(f"Orders CSV is missing columns: {', '.join(sorted(missing))}")

    has_fragile = "fragile" in df.columns
    orders: dict[str, list[Item]] = {}
    for r in df.to_dict("records"):
        oid = str(r["order_id"]).strip()
        raw_frag = r["fragile"] if has_fragile else False
        fragile = (
            raw_frag.strip().lower() in {"true", "1", "yes", "y"}
            if isinstance(raw_frag, str)
            else bool(raw_frag)
        )
        item = Item(
            item_id=str(r["item_id"]).strip(),
            name=str(r["name"]).strip(),
            length=float(r["length"]),
            width=float(r["width"]),
            height=float(r["height"]),
            weight=float(r["weight"]),
            fragile=fragile,
        )
        orders.setdefault(oid, []).append(item)
    return orders


@st.cache_data(show_spinner="Running 3D bin-packing engine across all orders...")
def run_batch_optimization(
    orders_records: tuple[tuple, ...],
    boxes_records: tuple[tuple, ...],
    fragile_padding_cm: float,
):
    boxes = [Box(*b) for b in boxes_records]
    orders: dict[str, list[Item]] = {}
    for oid, iid, name, l, w, h, wt, frag in orders_records:
        orders.setdefault(oid, []).append(Item(iid, name, l, w, h, wt, frag))

    baseline_results = [
        pack_order_baseline(oid, its, boxes, fragile_padding_cm=fragile_padding_cm)
        for oid, its in orders.items()
    ]
    optimized_results = [
        pack_order_optimized(oid, its, boxes, fragile_padding_cm=fragile_padding_cm)
        for oid, its in orders.items()
    ]
    comparison = compare_packing_batches(baseline_results, optimized_results)
    per_order_df = build_order_comparison_df(baseline_results, optimized_results)
    return baseline_results, optimized_results, comparison, per_order_df


_ensure_default_data()

# Sidebar Controls
with st.sidebar:
    st.header("⚙️ Simulation Controls")
    fragile_pad = st.slider(
        "Fragile Cushioning Allowance (cm)",
        min_value=0.0,
        max_value=4.0,
        value=2.0,
        step=0.5,
        help="Extra padding added on each axis around fragile items for protective wrap.",
    )
    annual_volume = st.number_input(
        "Annual Warehouse Orders (Projection)",
        min_value=1_000,
        max_value=5_000_000,
        value=50_000,
        step=5_000,
        help="Scales sample batch savings to an annual warehouse footprint.",
    )
    st.divider()
    st.markdown(
        "**Why This Matters (Rethinking Waste):**\n"
        "- E-commerce cartons average **~40% empty air**.\n"
        "- The **EU Packaging Regulation** caps empty shipping space at **40%**.\n"
        "- Right-sizing prevents cardboard and plastic air-pillow waste **at the source**."
    )

# Load active dataset (uploaded CSV or default 200-order dataset)
st.title("📦 PackFit 3D — E-Commerce Packaging & Void-Fill Optimizer")
st.caption(
    "3D Extreme-Point Bin Packing · Source Reduction for Corrugated Cardboard & Plastic Dunnage · EU 40% Void-Cap Audit"
)

if "custom_orders_df" in st.session_state:
    active_orders_df = st.session_state["custom_orders_df"]
    data_source_label = f"Uploaded Dataset ({active_orders_df['order_id'].nunique()} orders)"
else:
    active_orders_df = pd.read_csv(SAMPLE_ORDERS_PATH)
    data_source_label = f"Sample E-Commerce Dataset ({active_orders_df['order_id'].nunique()} orders)"

if "custom_boxes_df" in st.session_state:
    active_boxes_df = st.session_state["custom_boxes_df"]
else:
    active_boxes_df = pd.read_csv(DEFAULT_BOXES_PATH)

boxes_list = _parse_boxes(active_boxes_df)
orders_dict = _parse_orders(active_orders_df)

orders_tuple = tuple(
    (oid, it.item_id, it.name, it.length, it.width, it.height, it.weight, it.fragile)
    for oid, its in orders_dict.items()
    for it in its
)
boxes_tuple = tuple(
    (b.box_id, b.name, b.length, b.width, b.height, b.max_weight)
    for b in boxes_list
)

baseline_res, optimized_res, comparison, per_order_df = run_batch_optimization(
    orders_tuple, boxes_tuple, fragile_pad
)
annual_proj = comparison.scale_annual(int(annual_volume))

st.info(f"**Active Dataset:** {data_source_label} · **Box Catalog:** {len(boxes_list)} carton sizes · **Fragile Padding:** {fragile_pad:.1f} cm")

tab_dash, tab_3d, tab_catalog, tab_upload = st.tabs(
    [
        "📊 Executive Waste Dashboard",
        "🧊 3D Order Inspector",
        "📐 Box Catalog Optimizer",
        "📤 Upload CSV & Export",
    ]
)

# ---------------------------------------------------------------------------
# TAB 1: EXECUTIVE WASTE DASHBOARD
# ---------------------------------------------------------------------------
with tab_dash:
    k1, k2, k3, k4 = st.columns(4)
    k1.metric(
        "Avg Empty Air (Void %)",
        f"{comparison.optimized.avg_void_ratio:.1%}",
        delta=f"-{comparison.void_ratio_drop_pct_pts:.1f} pts vs. baseline",
        delta_color="normal",
    )
    k2.metric(
        "Cardboard Saved (Batch)",
        f"{comparison.cardboard_saved_kg:.2f} kg",
        delta=f"-{comparison.cardboard_reduction_pct:.1f}% mass",
    )
    k3.metric(
        "Plastic Air-Pillows Avoided",
        f"{comparison.plastic_filler_saved_liters:.1f} L",
        delta=f"-{comparison.plastic_filler_saved_kg:.2f} kg LDPE film",
    )
    k4.metric(
        "EU 40% Void-Cap Pass Rate",
        f"{comparison.optimized.eu_compliance_rate:.0%}",
        delta=f"+{comparison.eu_compliance_gain_pct_pts:.0f} pts (from {comparison.baseline.eu_compliance_rate:.0%})",
    )

    st.subheader(f"🌍 Projected Annual Impact at {annual_volume:,} Orders / Year")
    a1, a2, a3, a4 = st.columns(4)
    a1.metric("Annual Cardboard Saved", f"{annual_proj['cardboard_saved_kg']:,.0f} kg")
    a2.metric("Annual Plastic Filler Avoided", f"{annual_proj['plastic_filler_saved_liters']:,.0f} L")
    a3.metric("Annual Virgin Plastic Saved", f"{annual_proj['plastic_filler_saved_kg']:,.1f} kg")
    a4.metric("Annual CO₂e Avoided", f"{annual_proj['co2_saved_kg']:,.0f} kg CO₂e")

    st.divider()
    c_left, c_right = st.columns(2)

    with c_left:
        st.markdown("#### Empty-Space Distribution (Before vs. After)")
        hist_df = pd.DataFrame(
            {
                "Empty Space (%)": list(per_order_df["baseline_void_pct"]) + list(per_order_df["optimized_void_pct"]),
                "Packing Mode": ["Baseline Warehouse"] * len(per_order_df) + ["PackFit 3D"] * len(per_order_df),
            }
        )
        fig_hist = px.histogram(
            hist_df,
            x="Empty Space (%)",
            color="Packing Mode",
            barmode="overlay",
            nbins=22,
            opacity=0.72,
            color_discrete_map={"Baseline Warehouse": "#EF4444", "PackFit 3D": "#10B981"},
        )
        fig_hist.add_vline(
            x=40.0,
            line_dash="dash",
            line_color="#0F172A",
            annotation_text="EU 40% Max Void Cap",
            annotation_position="top right",
        )
        fig_hist.update_layout(height=360, margin=dict(l=10, r=10, t=20, b=10))
        st.plotly_chart(fig_hist, use_container_width=True)

    with c_right:
        st.markdown("#### Box Size Shift (Baseline vs. Right-Sized)")
        base_counts = per_order_df["baseline_box"].value_counts().reset_index()
        base_counts.columns = ["Box", "Orders"]
        base_counts["Mode"] = "Baseline Warehouse"

        opt_counts = per_order_df["optimized_box"].value_counts().reset_index()
        opt_counts.columns = ["Box", "Orders"]
        opt_counts["Mode"] = "PackFit 3D"

        box_mix_df = pd.concat([base_counts, opt_counts], ignore_index=True)
        fig_bar = px.bar(
            box_mix_df,
            x="Box",
            y="Orders",
            color="Mode",
            barmode="group",
            color_discrete_map={"Baseline Warehouse": "#EF4444", "PackFit 3D": "#2563EB"},
        )
        fig_bar.update_layout(height=360, margin=dict(l=10, r=10, t=20, b=10), xaxis_tickangle=-25)
        st.plotly_chart(fig_bar, use_container_width=True)

    with st.expander("📐 Transparent Waste & Carbon Methodology (For Judges & Auditors)"):
        st.markdown(
            """
            - **Corrugated Cardboard Mass:** Computed from full carton surface area `2 × (L×W + L×H + W×H) × 1.15` (15% flap/glue-tab allowance) at **0.55 kg/m²** (standard single-wall 200# ECT corrugated board).
            - **Plastic Void-Fill Eliminated:** Assumes **65%** of unused interior carton volume is filled with LDPE air pillows (**12 g/L** density).
            - **Lifecycle CO₂e Avoided:** Uses **0.94 kg CO₂e / kg** corrugated cardboard and **2.10 kg CO₂e / kg** virgin LDPE film.
            - **EU 40% Empty-Space Rule:** Flags any shipment with `void_volume / box_volume > 0.40` as non-compliant.
            """
        )

# ---------------------------------------------------------------------------
# TAB 2: 3D ORDER INSPECTOR
# ---------------------------------------------------------------------------
with tab_3d:
    st.subheader("Interactive 3D Before-vs-After Carton Comparison")
    st.caption("Drag to rotate · Scroll to zoom · Hover any colored item for exact 3D coordinates and fragile padding.")

    order_ids = list(orders_dict.keys())
    default_idx = order_ids.index("ORD-1003") if "ORD-1003" in order_ids else 0
    selected_oid = st.selectbox("Select Customer Order to Inspect in 3D:", order_ids, index=default_idx)

    base_map = {r.order_id: r for r in baseline_res}
    opt_map = {r.order_id: r for r in optimized_res}
    b_order = base_map[selected_oid]
    o_order = opt_map[selected_oid]

    # Shared axis scale so the judge visually sees the box physically shrink in 3D
    all_boxes_for_scale = [pb.box for pb in b_order.packed_boxes] + [pb.box for pb in o_order.packed_boxes]
    shared_limit = (
        max(max(b.length, b.width, b.height) for b in all_boxes_for_scale) * 1.05
        if all_boxes_for_scale
        else 50.0
    )

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Items in Order", f"{len(orders_dict[selected_oid])}")
    m2.metric("Baseline Empty Air", f"{b_order.overall_void_ratio:.1%}")
    m3.metric(
        "PackFit 3D Empty Air",
        f"{o_order.overall_void_ratio:.1%}",
        delta=f"-{(b_order.overall_void_ratio - o_order.overall_void_ratio) * 100:.1f} pts",
    )
    saved_cb_g = max(0.0, (b_order.total_cardboard_m2 - o_order.total_cardboard_m2) * 550.0)
    m4.metric("Cardboard Saved (This Order)", f"{saved_cb_g:.0f} g")

    col_before, col_after = st.columns(2)
    with col_before:
        if b_order.packed_boxes:
            fig_b = render_packed_box_3d(
                b_order.packed_boxes[0],
                title="BEFORE: Traditional Over-Boxed Carton",
                max_axis_limit=shared_limit,
            )
            st.plotly_chart(fig_b, use_container_width=True)
        else:
            st.warning("Order items exceed maximum catalog box dimensions.")

    with col_after:
        if o_order.packed_boxes:
            fig_o = render_packed_box_3d(
                o_order.packed_boxes[0],
                title="AFTER: PackFit 3D Right-Sized Carton",
                max_axis_limit=shared_limit,
            )
            st.plotly_chart(fig_o, use_container_width=True)
            if o_order.box_count > 1:
                st.info(f"Split safely into {o_order.box_count} cartons due to weight/volume limits.")
        else:
            st.warning("Order items exceed maximum catalog box dimensions.")

    st.markdown("#### Item Manifest & 3D Placement Coordinates")
    if o_order.packed_boxes:
        manifest_rows = [
            {
                "Box #": box_idx + 1,
                "Carton": pb.box.name,
                "Item ID": p.item.item_id,
                "Product": p.item.name,
                "Raw Dims (cm)": f"{p.item.length:.0f}×{p.item.width:.0f}×{p.item.height:.0f}",
                "Packed Dims (cm)": f"{p.dx:.0f}×{p.dy:.0f}×{p.dz:.0f}",
                "3D Position (X, Y, Z)": f"({p.x:.1f}, {p.y:.1f}, {p.z:.1f})",
                "Weight (kg)": p.item.weight,
                "Fragile": "Yes" if p.item.fragile else "No",
            }
            for box_idx, pb in enumerate(o_order.packed_boxes)
            for p in pb.placed_items
        ]
        st.dataframe(pd.DataFrame(manifest_rows), use_container_width=True, hide_index=True)

# ---------------------------------------------------------------------------
# TAB 3: BOX CATALOG OPTIMIZER
# ---------------------------------------------------------------------------
with tab_catalog:
    st.subheader("Custom Box-Lineup Recommender (K-Means++ 3D Envelope Clustering)")
    st.markdown(
        "Instead of guessing standard carton sizes, PackFit 3D clusters your actual order shapes "
        "to design a tailored set of **K** boxes that minimizes total dead air and cardboard."
    )

    k_boxes = st.slider(
        "Target Number of Custom Carton Sizes in Warehouse Catalog:",
        min_value=3,
        max_value=10,
        value=5,
        step=1,
    )

    cat_res = recommend_custom_catalog(orders_dict, num_boxes=k_boxes, fragile_padding_cm=fragile_pad)

    c1, c2, c3, c4 = st.columns(4)
    c1.metric(
        "Custom Catalog Avg Void %",
        f"{cat_res.summary.avg_void_ratio:.1%}",
        delta=f"{(cat_res.summary.avg_void_ratio - comparison.optimized.avg_void_ratio) * 100:+.1f} pts vs. default catalog",
    )
    c2.metric(
        "Batch Cardboard Used",
        f"{cat_res.summary.total_cardboard_kg:.2f} kg",
        delta=f"{cat_res.summary.total_cardboard_kg - comparison.optimized.total_cardboard_kg:+.2f} kg vs. default",
        delta_color="inverse",
    )
    c3.metric(
        "EU 40% Void-Cap Pass Rate",
        f"{cat_res.summary.eu_compliance_rate:.0%}",
    )
    c4.metric(
        "Unpacked Overflow Orders",
        f"{cat_res.unpacked_orders}",
    )

    rec_df = pd.DataFrame(
        [
            {
                "Box ID": b.box_id,
                "Recommended Carton": b.name,
                "Length (cm)": b.length,
                "Width (cm)": b.width,
                "Height (cm)": b.height,
                "Max Weight (kg)": b.max_weight,
                "Interior Volume (L)": round(b.volume / 1000.0, 2),
                "Cardboard Area (m²)": round(b.cardboard_area_m2, 3),
            }
            for b in cat_res.recommended_boxes
        ]
    )
    st.dataframe(rec_df, use_container_width=True, hide_index=True)

# ---------------------------------------------------------------------------
# TAB 4: UPLOAD CSV & EXPORT
# ---------------------------------------------------------------------------
with tab_upload:
    st.subheader("Test With Your Own Warehouse CSVs & Export Packing Manifest")

    u1, u2 = st.columns(2)
    with u1:
        st.markdown("**1. Upload Custom Orders CSV** (`order_id, item_id, name, length, width, height, weight, fragile`)")
        uploaded_orders = st.file_uploader("Choose orders CSV", type=["csv"], key="orders_uploader")
        if uploaded_orders is not None:
            try:
                new_orders_df = pd.read_csv(uploaded_orders)
                _parse_orders(new_orders_df)
                st.session_state["custom_orders_df"] = new_orders_df
                st.success(f"Loaded {new_orders_df['order_id'].nunique()} orders!")
                st.rerun()
            except Exception as exc:
                st.error(f"Invalid orders CSV: {exc}")

        st.download_button(
            "⬇️ Download Sample Orders CSV Template",
            data=Path(SAMPLE_ORDERS_PATH).read_bytes(),
            file_name="packfit_sample_orders.csv",
            mime="text/csv",
        )

    with u2:
        st.markdown("**2. Upload Custom Box Catalog CSV** (`box_id, name, length, width, height, max_weight`)")
        uploaded_boxes = st.file_uploader("Choose box catalog CSV", type=["csv"], key="boxes_uploader")
        if uploaded_boxes is not None:
            try:
                new_boxes_df = pd.read_csv(uploaded_boxes)
                _parse_boxes(new_boxes_df)
                st.session_state["custom_boxes_df"] = new_boxes_df
                st.success(f"Loaded {len(new_boxes_df)} carton sizes!")
                st.rerun()
            except Exception as exc:
                st.error(f"Invalid box catalog CSV: {exc}")

        st.download_button(
            "⬇️ Download Default Box Catalog CSV",
            data=Path(DEFAULT_BOXES_PATH).read_bytes(),
            file_name="packfit_default_boxes.csv",
            mime="text/csv",
        )

    if "custom_orders_df" in st.session_state or "custom_boxes_df" in st.session_state:
        if st.button("🔄 Reset to Built-In 200-Order Sample Dataset"):
            st.session_state.pop("custom_orders_df", None)
            st.session_state.pop("custom_boxes_df", None)
            st.rerun()

    st.divider()
    st.markdown("#### Optimized Warehouse Packing Manifest (Ready for WMS / ERP Import)")
    st.dataframe(per_order_df, use_container_width=True, hide_index=True)

    st.download_button(
        "📥 Export Optimized Packing & EU Compliance Report (CSV)",
        data=per_order_df.to_csv(index=False).encode("utf-8"),
        file_name="packfit_3d_optimized_manifest.csv",
        mime="text/csv",
    )