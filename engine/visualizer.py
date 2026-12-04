from __future__ import annotations
import plotly.graph_objects as go
from engine.models import Box, PackedBox, PlacedItem

ITEM_PALETTE = [
    "#2563EB",  # Royal Blue
    "#10B981",  # Emerald
    "#F59E0B",  # Amber
    "#8B5CF6",  # Violet
    "#EC4899",  # Pink
    "#06B6D4",  # Cyan
    "#F97316",  # Orange
    "#14B8A6",  # Teal
    "#6366F1",  # Indigo
    "#84CC16",  # Lime
]


def _cuboid_vertices_and_faces(
    x0: float, y0: float, z0: float,
    dx: float, dy: float, dz: float,
) -> tuple[list[float], list[float], list[float], list[int], list[int], list[int]]:
    """Returns 8 corner vertices and 12 triangle indices for a 3D cuboid."""
    x1, y1, z1 = x0 + dx, y0 + dy, z0 + dz
    vx = [x0, x1, x1, x0, x0, x1, x1, x0]
    vy = [y0, y0, y1, y1, y0, y0, y1, y1]
    vz = [z0, z0, z0, z0, z1, z1, z1, z1]

    # 12 triangles (2 per cuboid face)
    ti = [0, 0, 4, 4, 0, 0, 3, 3, 0, 0, 1, 1]
    tj = [1, 2, 6, 7, 5, 4, 2, 6, 3, 7, 5, 6]
    tk = [2, 3, 5, 6, 1, 5, 6, 7, 7, 4, 6, 2]
    return vx, vy, vz, ti, tj, tk


def _wireframe_trace(
    x0: float, y0: float, z0: float,
    dx: float, dy: float, dz: float,
    color: str,
    width: float = 3.0,
    dash: str = "solid",
    name: str = "Box Outline",
    showlegend: bool = False,
) -> go.Scatter3d:
    """Builds the 12-edge 3D wireframe lines for a box or item border."""
    x1, y1, z1 = x0 + dx, y0 + dy, z0 + dz
    edges = [
        # Bottom loop
        ((x0, y0, z0), (x1, y0, z0)),
        ((x1, y0, z0), (x1, y1, z0)),
        ((x1, y1, z0), (x0, y1, z0)),
        ((x0, y1, z0), (x0, y0, z0)),
        # Top loop
        ((x0, y0, z1), (x1, y0, z1)),
        ((x1, y0, z1), (x1, y1, z1)),
        ((x1, y1, z1), (x0, y1, z1)),
        ((x0, y1, z1), (x0, y0, z1)),
        # 4 vertical pillars
        ((x0, y0, z0), (x0, y0, z1)),
        ((x1, y0, z0), (x1, y0, z1)),
        ((x1, y1, z0), (x1, y1, z1)),
        ((x0, y1, z0), (x0, y1, z1)),
    ]

    xs: list[float | None] = []
    ys: list[float | None] = []
    zs: list[float | None] = []
    for (ax, ay, az), (bx, by, bz) in edges:
        xs.extend([ax, bx, None])
        ys.extend([ay, by, None])
        zs.extend([az, bz, None])

    return go.Scatter3d(
        x=xs,
        y=ys,
        z=zs,
        mode="lines",
        line=dict(color=color, width=width, dash=dash),
        name=name,
        showlegend=showlegend,
        hoverinfo="skip",
    )


def _item_mesh_trace(placed: PlacedItem, color: str, idx: int) -> go.Mesh3d:
    """Creates a shaded 3D cuboid mesh with hover metadata for one packed item."""
    vx, vy, vz, ti, tj, tk = _cuboid_vertices_and_faces(
        placed.x, placed.y, placed.z, placed.dx, placed.dy, placed.dz
    )
    fragile_tag = "Yes (+2 cm pad)" if placed.item.fragile else "No"
    hover_text = (
        f"<b>{placed.item.name}</b> ({placed.item.item_id})<br>"
        f"Raw Size: {placed.item.length:.0f} × {placed.item.width:.0f} × {placed.item.height:.0f} cm<br>"
        f"Packed Footprint: {placed.dx:.0f} × {placed.dy:.0f} × {placed.dz:.0f} cm<br>"
        f"Anchor (X,Y,Z): ({placed.x:.1f}, {placed.y:.1f}, {placed.z:.1f})<br>"
        f"Weight: {placed.item.weight:.2f} kg | Fragile: {fragile_tag}"
    )
    label = f"{placed.item.name} ({placed.item.item_id})"

    return go.Mesh3d(
        x=vx,
        y=vy,
        z=vz,
        i=ti,
        j=tj,
        k=tk,
        color=color,
        opacity=0.88,
        flatshading=True,
        lighting=dict(ambient=0.65, diffuse=0.85, specular=0.25, roughness=0.5),
        name=label,
        legendgroup=f"item_{idx}",
        showlegend=True,
        text=[hover_text] * 8,
        hoverinfo="text",
    )


def render_packed_box_3d(
    packed_box: PackedBox,
    title: str,
    max_axis_limit: float | None = None,
    height: int = 470,
) -> go.Figure:
    """
    Renders an interactive 3D shipping carton with all placed items inside.
    Pass `max_axis_limit` when comparing two boxes side-by-side so their
    physical scale matches accurately.
    """
    box: Box = packed_box.box
    fig = go.Figure()

    # Subtle translucent tint on the outer shipping box walls
    bvx, bvy, bvz, bti, btj, btk = _cuboid_vertices_and_faces(
        0.0, 0.0, 0.0, box.length, box.width, box.height
    )
    wall_tint = "#10B981" if packed_box.eu_compliant else "#EF4444"
    fig.add_trace(
        go.Mesh3d(
            x=bvx,
            y=bvy,
            z=bvz,
            i=bti,
            j=btj,
            k=btk,
            color=wall_tint,
            opacity=0.06,
            flatshading=True,
            name=f"Carton: {box.name}",
            showlegend=False,
            hoverinfo="skip",
        )
    )

    # Crisp outer carton wireframe
    border_color = "#0F172A" if packed_box.eu_compliant else "#DC2626"
    fig.add_trace(
        _wireframe_trace(
            0.0, 0.0, 0.0,
            box.length, box.width, box.height,
            color=border_color,
            width=4.5,
            dash="solid",
            name=f"Outer Box ({box.length:.0f}×{box.width:.0f}×{box.height:.0f} cm)",
            showlegend=True,
        )
    )

    # Render each packed item cuboid + crisp dark edge outline
    for idx, placed in enumerate(packed_box.placed_items):
        color = ITEM_PALETTE[idx % len(ITEM_PALETTE)]
        fig.add_trace(_item_mesh_trace(placed, color, idx))
        fig.add_trace(
            _wireframe_trace(
                placed.x, placed.y, placed.z,
                placed.dx, placed.dy, placed.dz,
                color="#1E293B",
                width=2.0,
                dash="dot" if placed.item.fragile else "solid",
                showlegend=False,
            )
        )

    axis_max = max_axis_limit if max_axis_limit is not None else max(box.length, box.width, box.height) * 1.05
    status_badge = "EU COMPLIANT (≤40% Void)" if packed_box.eu_compliant else "OVER 40% VOID CAP"

    fig.update_layout(
        title=dict(
            text=(
                f"<b>{title}</b><br>"
                f"<span style='font-size:12px;color:#475569;'>"
                f"{box.name} ({box.length:.0f}×{box.width:.0f}×{box.height:.0f} cm) · "
                f"Empty Space: <b>{packed_box.void_ratio:.1%}</b> · {status_badge}</span>"
            ),
            x=0.02,
            y=0.95,
        ),
        height=height,
        margin=dict(l=10, r=10, t=72, b=10),
        legend=dict(
            orientation="h",
            yanchor="bottom",
            y=-0.16,
            xanchor="left",
            x=0.0,
            font=dict(size=11),
        ),
        scene=dict(
            xaxis=dict(title="Length (cm)", range=[0, axis_max], backgroundcolor="#F8FAFC", gridcolor="#E2E8F0"),
            yaxis=dict(title="Width (cm)", range=[0, axis_max], backgroundcolor="#F8FAFC", gridcolor="#E2E8F0"),
            zaxis=dict(title="Height (cm)", range=[0, axis_max], backgroundcolor="#F8FAFC", gridcolor="#E2E8F0"),
            aspectmode="cube",
            camera=dict(eye=dict(x=1.55, y=1.55, z=1.15)),
        ),
    )
    return fig