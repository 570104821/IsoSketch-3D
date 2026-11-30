# SPDX-License-Identifier: GPL-3.0-or-later
"""3D guide lines, preview geometry, and 2D snap indicator gizmos."""

from __future__ import annotations

import math

from ..constants import (
    COLOR_GUIDE_LINE,
    COLOR_LIMIT_WARNING,
    COLOR_PREVIEW_FILL,
    COLOR_PREVIEW_LINE,
)
from .renderer import (
    OverlayState,
    draw_dashed_lines_3d,
    draw_polyline_2d,
    draw_polyline_3d,
    draw_tris_3d,
    get_ui_scale,
)


def draw_guides_3d(context) -> None:
    """Render persistent tape-measure guide lines stored on scene.isosketch."""
    scene = getattr(context, "scene", None)
    props = getattr(scene, "isosketch", None) if scene is not None else None
    region = getattr(context, "region", None)
    if props is None or region is None:
        return
    guides = getattr(props, "guides", None)
    if not guides:
        return

    segments: list[tuple[tuple[float, float, float], tuple[float, float, float]]] = []
    for g in guides:
        p1 = tuple(g.p1)
        p2 = tuple(g.p2)
        if g.is_infinite:
            dx = p2[0] - p1[0]
            dy = p2[1] - p1[1]
            dz = p2[2] - p1[2]
            length = math.sqrt(dx * dx + dy * dy + dz * dz)
            if length > 1e-6:
                ux, uy, uz = dx / length, dy / length, dz / length
                span = 5000.0
                mid = ((p1[0] + p2[0]) * 0.5, (p1[1] + p2[1]) * 0.5, (p1[2] + p2[2]) * 0.5)
                a = (mid[0] - ux * span, mid[1] - uy * span, mid[2] - uz * span)
                b = (mid[0] + ux * span, mid[1] + uy * span, mid[2] + uz * span)
                segments.append((a, b))
                continue
        segments.append((p1, p2))

    if segments:
        draw_dashed_lines_3d(
            segments,
            color=COLOR_GUIDE_LINE,
            line_width=1.4,
            region=region,
            ui_scale=get_ui_scale(context),
            dash_count=40,
        )


def draw_modal_preview_3d(context, state: OverlayState) -> None:
    """Render live preview wireframe, translucent face preview, axis lock, and hover guides."""
    region = getattr(context, "region", None)
    if region is None:
        return
    ui_scale = get_ui_scale(context)
    line_col = state.preview_color or COLOR_PREVIEW_LINE
    fill_col = (
        (0.937, 0.267, 0.267, 0.22)
        if state.preview_color == COLOR_LIMIT_WARNING
        else COLOR_PREVIEW_FILL
    )

    if state.preview_fill_tris:
        draw_tris_3d(state.preview_fill_tris, fill_col)

    if state.preview_loop and len(state.preview_loop) >= 2:
        draw_polyline_3d(
            state.preview_loop,
            color=line_col,
            line_width=2.0,
            region=region,
            ui_scale=ui_scale,
            closed=False,
        )

    if state.preview_edges:
        flat_pts: list[tuple[float, float, float]] = []
        for a, b in state.preview_edges:
            flat_pts.append(a)
            flat_pts.append(b)
        draw_polyline_3d(
            flat_pts,
            color=line_col,
            line_width=2.0,
            region=region,
            ui_scale=ui_scale,
            segments_mode=True,
        )

    if state.axis_lock_segment is not None:
        a, b, color = state.axis_lock_segment
        draw_polyline_3d(
            [a, b],
            color=color,
            line_width=1.8,
            region=region,
            ui_scale=ui_scale,
            segments_mode=True,
        )

    if state.hover_guides:
        by_color: dict[tuple[float, float, float, float], list[tuple[tuple[float, float, float], tuple[float, float, float]]]] = {}
        for a, b, col in state.hover_guides:
            by_color.setdefault(col, []).append((a, b))
        for col, segs in by_color.items():
            draw_dashed_lines_3d(
                segs,
                color=col,
                line_width=1.4,
                region=region,
                ui_scale=ui_scale,
                dash_count=14,
            )


def draw_snap_marker_2d(context, state: OverlayState) -> None:
    """Render the colored snap symbol at the snapped 3D point projected to screen space."""
    if state.snap_point_3d is None or not state.snap_kind:
        return

    from bpy_extras.view3d_utils import location_3d_to_region_2d
    from mathutils import Vector

    region = getattr(context, "region", None)
    rv3d = getattr(context, "region_data", None)
    if region is None or rv3d is None:
        return

    pos_2d = location_3d_to_region_2d(region, rv3d, Vector(state.snap_point_3d))
    if pos_2d is None:
        return

    cx, cy = float(pos_2d.x), float(pos_2d.y)
    ui_scale = get_ui_scale(context)
    r = 6.0 * ui_scale
    col = state.snap_color
    kind = state.snap_kind

    if kind == "ENDPOINT":
        pts = [(cx - r, cy - r), (cx + r, cy - r), (cx + r, cy + r), (cx - r, cy + r)]
        draw_polyline_2d(pts, col, 2.2, region, ui_scale=1.0, closed=True)
    elif kind == "INTERSECTION":
        pts = [(cx - r, cy - r), (cx + r, cy + r), (cx - r, cy + r), (cx + r, cy - r)]
        draw_polyline_2d(pts, col, 2.2, region, ui_scale=1.0, segments_mode=True)
    elif kind == "CIRCLE_CENTER":
        pts = [
            (cx + r * math.cos(2.0 * math.pi * i / 16), cy + r * math.sin(2.0 * math.pi * i / 16))
            for i in range(16)
        ]
        draw_polyline_2d(pts, col, 2.0, region, ui_scale=1.0, closed=True)
    elif kind in ("MIDPOINT", "ON_FACE"):
        pts = [(cx, cy - r), (cx + r, cy), (cx, cy + r), (cx - r, cy)]
        draw_polyline_2d(pts, col, 2.0, region, ui_scale=1.0, closed=True)
    else:
        # ON_EDGE, ON_GUIDE, GRID, BASE_PLANE -> small square/cross
        pts = [(cx - r, cy), (cx + r, cy), (cx, cy - r), (cx, cy + r)]
        draw_polyline_2d(pts, col, 1.8, region, ui_scale=1.0, segments_mode=True)
