# SPDX-License-Identifier: GPL-3.0-or-later
"""2D outline shape generators and BMesh builders (Line, Rectangle, Circle, Offset)."""

from __future__ import annotations

import json
import math

from ..constants import (
    CIRCLES_PROP_KEY,
    DEFAULT_CIRCLE_SEGMENTS,
    EPSILON_DIST,
    MAX_CIRCLE_SEGMENTS,
    MIN_CIRCLE_SEGMENTS,
)
from .auto_split import AutoSplitResult, auto_split_closed_loop, auto_split_polyline
from .plane import LocalPlane, Vec3, compute_offset_polygon_2d, ensure_ccw_2d


def generate_rectangle_points(
    plane: LocalPlane,
    p1: Vec3,
    p2: Vec3,
    centered: bool = False,
    lock_square: bool = False,
) -> list[Vec3]:
    """Generate 4 coplanar 3D corner points for a rectangle on plane."""
    u1, v1 = plane.to_2d(p1)
    u2, v2 = plane.to_2d(p2)
    du = u2 - u1
    dv = v2 - v1

    if lock_square:
        side = max(abs(du), abs(dv))
        du = math.copysign(side, du if abs(du) > 1e-9 else 1.0)
        dv = math.copysign(side, dv if abs(dv) > 1e-9 else 1.0)

    if centered:
        corners_2d = [
            (u1 - du, v1 - dv),
            (u1 + du, v1 - dv),
            (u1 + du, v1 + dv),
            (u1 - du, v1 + dv),
        ]
    else:
        corners_2d = [
            (u1, v1),
            (u1 + du, v1),
            (u1 + du, v1 + dv),
            (u1, v1 + dv),
        ]

    return [plane.to_3d(u, v) for (u, v) in corners_2d]


def generate_rectangle_from_size(
    plane: LocalPlane,
    origin_pt: Vec3,
    width: float,
    height: float,
    sign_u: float = 1.0,
    sign_v: float = 1.0,
    centered: bool = False,
) -> list[Vec3]:
    """Generate 4 coplanar 3D corner points from exact (width, height) in mm."""
    u0, v0 = plane.to_2d(origin_pt)
    w = abs(float(width))
    h = abs(float(height))
    su = 1.0 if sign_u >= 0.0 else -1.0
    sv = 1.0 if sign_v >= 0.0 else -1.0

    if centered:
        hw, hh = 0.5 * w, 0.5 * h
        corners_2d = [
            (u0 - hw, v0 - hh),
            (u0 + hw, v0 - hh),
            (u0 + hw, v0 + hh),
            (u0 - hw, v0 + hh),
        ]
    else:
        corners_2d = [
            (u0, v0),
            (u0 + su * w, v0),
            (u0 + su * w, v0 + sv * h),
            (u0, v0 + sv * h),
        ]
    return [plane.to_3d(u, v) for (u, v) in corners_2d]


def generate_circle_points(
    plane: LocalPlane,
    center: Vec3,
    radius: float,
    segments: int = DEFAULT_CIRCLE_SEGMENTS,
    start_angle: float = 0.0,
) -> list[Vec3]:
    """Generate regular N-gon inscribed vertices aligned to plane local U axis."""
    segs = max(MIN_CIRCLE_SEGMENTS, min(MAX_CIRCLE_SEGMENTS, int(segments)))
    r = abs(float(radius))
    cu, cv = plane.to_2d(center)
    pts: list[Vec3] = []
    for i in range(segs):
        ang = start_angle + (2.0 * math.pi * i) / segs
        pts.append(plane.to_3d(cu + r * math.cos(ang), cv + r * math.sin(ang)))
    return pts


def create_polyline(
    bm,
    points_3d: list[Vec3],
    plane: LocalPlane,
    close_loop: bool = False,
) -> AutoSplitResult:
    """Create a polyline or closed polygon on bm with coplanar auto-split."""
    if close_loop and len(points_3d) >= 3:
        return auto_split_closed_loop(bm, points_3d, plane)
    return auto_split_polyline(bm, points_3d, plane, close_if_loop=True)


def create_rectangle(
    bm,
    p1: Vec3,
    p2: Vec3,
    plane: LocalPlane,
    centered: bool = False,
    lock_square: bool = False,
) -> AutoSplitResult:
    """Create a rectangle on bm with coplanar auto-split."""
    pts = generate_rectangle_points(plane, p1, p2, centered=centered, lock_square=lock_square)
    return auto_split_closed_loop(bm, pts, plane)


def create_rectangle_by_size(
    bm,
    p1: Vec3,
    width: float,
    height: float,
    plane: LocalPlane,
    sign_u: float = 1.0,
    sign_v: float = 1.0,
    centered: bool = False,
) -> AutoSplitResult:
    """Create a rectangle of exact (width, height) mm on bm with coplanar auto-split."""
    if abs(width) <= EPSILON_DIST or abs(height) <= EPSILON_DIST:
        raise ValueError("Rectangle dimensions must be larger than EPSILON_DIST")
    pts = generate_rectangle_from_size(
        plane, p1, width, height, sign_u=sign_u, sign_v=sign_v, centered=centered
    )
    return auto_split_closed_loop(bm, pts, plane)


def record_circle_metadata(
    obj,
    center_world: Vec3,
    normal_world: Vec3,
    radius: float,
    segments: int,
) -> None:
    """Store circle center metadata on obj for Circle Center snap (RF-03)."""
    if obj is None:
        return
    try:
        raw = obj.get(CIRCLES_PROP_KEY, "[]")
        entries = json.loads(raw) if isinstance(raw, str) else list(raw)
    except Exception:
        entries = []

    entries.append({
        "center": [float(center_world[0]), float(center_world[1]), float(center_world[2])],
        "normal": [float(normal_world[0]), float(normal_world[1]), float(normal_world[2])],
        "radius": float(radius),
        "segments": int(segments),
    })
    # Keep bounded list of recent circles
    if len(entries) > 256:
        entries = entries[-256:]
    obj[CIRCLES_PROP_KEY] = json.dumps(entries)


def create_circle(
    bm,
    center: Vec3,
    radius: float,
    segments: int,
    plane: LocalPlane,
    obj=None,
    world_matrix=None,
) -> AutoSplitResult:
    """Create a circle/regular polygon on bm with auto-split and circle center metadata."""
    if abs(radius) <= EPSILON_DIST:
        raise ValueError("Circle radius must be larger than EPSILON_DIST")
    pts = generate_circle_points(plane, center, radius, segments=segments)
    res = auto_split_closed_loop(bm, pts, plane)

    if obj is not None:
        if world_matrix is not None:
            from mathutils import Vector

            cw = world_matrix @ Vector(center)
            nw = (world_matrix.to_3x3().inverted_safe().transposed() @ Vector(plane.normal)).normalized()
            record_circle_metadata(
                obj,
                (float(cw.x), float(cw.y), float(cw.z)),
                (float(nw.x), float(nw.y), float(nw.z)),
                abs(float(radius)),
                int(segments),
            )
        else:
            record_circle_metadata(obj, center, plane.normal, abs(float(radius)), int(segments))
    return res


def offset_face(
    bm,
    face,
    signed_distance: float,
) -> tuple[AutoSplitResult, float, bool]:
    """Offset a BMFace's boundary inward (> 0) or outward (< 0) with automatic clamping.

    Returns (AutoSplitResult, actual_distance_used, was_clamped).
    """
    if face is None or not face.is_valid:
        raise ValueError("Invalid target face for offset")

    plane = LocalPlane.from_bmesh_face(face)
    poly_2d = ensure_ccw_2d([plane.to_2d((v.co.x, v.co.y, v.co.z)) for v in face.verts])
    offset_2d, actual_dist, was_clamped = compute_offset_polygon_2d(
        poly_2d, signed_distance=signed_distance, eps=EPSILON_DIST
    )

    if abs(actual_dist) <= EPSILON_DIST:
        return (AutoSplitResult(), 0.0, was_clamped)

    pts_3d = [plane.to_3d(u, v) for (u, v) in offset_2d]

    if actual_dist > 0.0:
        # Inward offset: auto-split on the target face (and any coplanar subfaces)
        res = auto_split_closed_loop(bm, pts_3d, plane)
        return (res, actual_dist, was_clamped)

    # Outward offset: build outer ring quads around the face if free, or auto-split if coplanar faces exist
    target_normal = tuple(face.normal)
    orig_verts = list(face.verts)
    # Match orig_verts order to poly_2d (CCW in plane)
    orig_2d = [plane.to_2d((v.co.x, v.co.y, v.co.z)) for v in orig_verts]
    from .plane import polygon_signed_area_2d
    if polygon_signed_area_2d(orig_2d) < 0.0:
        orig_verts.reverse()

    # Check if outward contour overlaps any other coplanar face -> use auto_split_closed_loop
    outer_res = auto_split_closed_loop(bm, pts_3d, plane)
    if len(outer_res.created_faces) > 1:
        return (outer_res, actual_dist, was_clamped)

    # If standalone 2D face expanded outward, connect inner loop to outer loop cleanly
    # (auto_split_closed_loop handled it as standalone face if there were no coplanar faces;
    # wait: orig_verts was coplanar, so let's keep original face and create outer ring!)
    # Actually in auto_split_closed_loop above, `affected` checked whether new segs overlap `face`.
    # An outward offset surrounds `face` without crossing its edges, so `affected` was empty!
    # Remove the redundant full cover face created above and build the ring quads cleanly if face still exists.
    if face.is_valid:
        for cf in list(outer_res.created_faces):
            if cf.is_valid and cf != face:
                bm.faces.remove(cf)
        from .manifold_guard import sanitize_bmesh
        new_verts = []
        for p3 in pts_3d:
            nv = None
            for v in bm.verts:
                if v.is_valid and math.dist((v.co.x, v.co.y, v.co.z), p3) <= EPSILON_DIST:
                    nv = v
                    break
            if nv is None:
                nv = bm.verts.new(p3)
            new_verts.append(nv)

        ring_res = AutoSplitResult()
        n = len(orig_verts)
        for i in range(n):
            v0 = orig_verts[i]
            v1 = orig_verts[(i + 1) % n]
            w1 = new_verts[(i + 1) % n]
            w0 = new_verts[i]
            try:
                qf = bm.faces.new([v0, v1, w1, w0])
                qf.normal_update()
                if qf.normal.dot(face.normal) < 0.0:
                    qf.normal_flip()
                ring_res.created_faces.append(qf)
                ring_res.outer_faces.append(qf)
            except ValueError:
                pass
        ring_res.inner_faces.append(face)
        ring_res.split_count = len(ring_res.created_faces)
        sanitize_bmesh(bm, preserve_open_wires=False)
        return (ring_res, actual_dist, was_clamped)

    return (outer_res, actual_dist, was_clamped)
