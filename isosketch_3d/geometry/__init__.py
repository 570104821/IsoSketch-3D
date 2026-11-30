# SPDX-License-Identifier: GPL-3.0-or-later
"""BMesh 2D/3D geometry kernel for IsoSketch 3D."""

from __future__ import annotations

from .bevel_ops import BevelResult, bevel_edges, bevel_face_perimeter, collect_face_bevel_edges, filter_bevelable_edges
from .manifold_guard import check_manifold_status, ensure_outward_normals_per_shell, remove_internal_faces, sanitize_bmesh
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
from .push_pull import PushPullLimit, PushPullResult, analyze_push_pull_limits, push_pull_face

__all__ = [
    "BevelResult",
    "LocalPlane",
    "PushPullLimit",
    "PushPullResult",
    "analyze_push_pull_limits",
    "bevel_edges",
    "bevel_face_perimeter",
    "check_manifold_status",
    "collect_face_bevel_edges",
    "compute_offset_polygon_2d",
    "ensure_ccw_2d",
    "ensure_outward_normals_per_shell",
    "filter_bevelable_edges",
    "find_two_bridges_2d",
    "point_in_polygon_2d",
    "point_on_segment_2d",
    "polygon_signed_area_2d",
    "push_pull_face",
    "remove_internal_faces",
    "sanitize_bmesh",
    "segment_intersection_2d",
]
