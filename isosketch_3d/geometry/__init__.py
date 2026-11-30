# SPDX-License-Identifier: GPL-3.0-or-later
"""BMesh 2D/3D geometry kernel for IsoSketch 3D."""

from __future__ import annotations

from .plane import (
    LocalPlane,
    compute_offset_polygon_2d,
    ensure_ccw_2d,
    find_two_bridges_2d,
    point_in_polygon_2d,
    point_on_segment_2d,
    polygon_signed_area_2d,
    segment_intersection_2d,
)

__all__ = [
    "LocalPlane",
    "compute_offset_polygon_2d",
    "ensure_ccw_2d",
    "find_two_bridges_2d",
    "point_in_polygon_2d",
    "point_on_segment_2d",
    "polygon_signed_area_2d",
    "segment_intersection_2d",
]
