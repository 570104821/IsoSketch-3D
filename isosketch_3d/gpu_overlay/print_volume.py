# SPDX-License-Identifier: GPL-3.0-or-later
"""Non-exportable visual printer build volume bounding box overlay (RF-01.3)."""

from __future__ import annotations

from ..constants import (
    COLOR_DIAG_INVERTED,
    COLOR_DIAG_NON_MANIFOLD,
    COLOR_DIAG_OVERHANG,
    COLOR_DIAG_THIN_WALL,
    COLOR_PRINT_VOLUME,
)
from ..core.scene_setup import get_printer_volume_dimensions
from .renderer import draw_polyline_3d, draw_tris_3d, get_ui_scale


def get_printer_volume_edges(
    dims_mm: tuple[float, float, float],
    centered: bool = True,
) -> list[tuple[float, float, float]]:
    """Return 24-vertex line-segment list representing the build volume box in mm."""
    sx, sy, sz = dims_mm
    if centered:
        x0, x1 = -sx * 0.5, sx * 0.5
        y0, y1 = -sy * 0.5, sy * 0.5
    else:
        x0, x1 = 0.0, sx
        y0, y1 = 0.0, sy
    z0, z1 = 0.0, sz

    p000 = (x0, y0, z0)
    p100 = (x1, y0, z0)
    p110 = (x1, y1, z0)
    p010 = (x0, y1, z0)
    p001 = (x0, y0, z1)
    p101 = (x1, y0, z1)
    p111 = (x1, y1, z1)
    p011 = (x0, y1, z1)

    return [
        p000, p100, p100, p110, p110, p010, p010, p000,
        p001, p101, p101, p111, p111, p011, p011, p001,
        p000, p001, p100, p101, p110, p111, p010, p011,
    ]


def draw_printer_volume(context) -> None:
    """Draw the printer build volume wireframe if enabled on the active scene."""
    scene = getattr(context, "scene", None)
    props = getattr(scene, "isosketch", None) if scene is not None else None
    region = getattr(context, "region", None)
    if props is None or region is None:
        return
    if not getattr(props, "show_printer_volume", False):
        return

    dims = get_printer_volume_dimensions(scene)
    centered = bool(getattr(props, "printer_centered", True))
    verts = get_printer_volume_edges(dims, centered=centered)
    draw_polyline_3d(
        verts,
        color=COLOR_PRINT_VOLUME,
        line_width=1.2,
        region=region,
        ui_scale=get_ui_scale(context),
        segments_mode=True,
    )


def draw_diagnostics_overlay(context, diag_data) -> None:
    """Draw color-coded 3D print diagnostic overlays (non-manifold, inverted, thin walls, overhangs)."""
    scene = getattr(context, "scene", None)
    props = getattr(scene, "isosketch", None) if scene is not None else None
    region = getattr(context, "region", None)
    if props is None or region is None or diag_data is None:
        return
    if not getattr(props, "show_diagnostics_overlay", False):
        return

    if diag_data.overhang_tris:
        draw_tris_3d(diag_data.overhang_tris, color=COLOR_DIAG_OVERHANG)
    if diag_data.thin_wall_tris:
        draw_tris_3d(diag_data.thin_wall_tris, color=COLOR_DIAG_THIN_WALL)
    if diag_data.inverted_tris:
        draw_tris_3d(diag_data.inverted_tris, color=COLOR_DIAG_INVERTED)
    if diag_data.non_manifold_edge_coords:
        draw_polyline_3d(
            diag_data.non_manifold_edge_coords,
            color=COLOR_DIAG_NON_MANIFOLD,
            line_width=3.0,
            region=region,
            ui_scale=get_ui_scale(context),
            segments_mode=True,
        )
