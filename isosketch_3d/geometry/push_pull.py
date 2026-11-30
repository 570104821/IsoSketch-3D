# SPDX-License-Identifier: GPL-3.0-or-later
"""Smart SketchUp-style Push-Pull BMesh kernel (extrude, pocket, through-cut, step, clamp)."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from ..constants import EPSILON_AREA, EPSILON_DIST, THROUGH_CUT_TOL
from .auto_split import _split_edge_at_2d_points, auto_split_closed_loop
from .manifold_guard import sanitize_bmesh
from .plane import (
    LocalPlane,
    Vec2,
    Vec3,
    ensure_ccw_2d,
    point_in_polygon_2d,
    polygon_signed_area_2d,
    segment_intersection_2d,
)


@dataclass
class PushPullLimit:
    """Inward limit analysis along -face.normal."""

    max_inward_depth: float | None = None
    is_through_cut: bool = False
    through_cut_depth: float | None = None
    opposing_faces: list = field(default_factory=list)
    reason: str = "NONE"


@dataclass
class PushPullResult:
    """Metadata and manifold status returned after push_pull_face."""

    mode: str
    requested_distance: float
    actual_distance: float
    clamped: bool = False
    did_through_cut: bool = False
    limit_reason: str = "NONE"
    active_faces: list = field(default_factory=list)
    manifold_status: dict = field(default_factory=dict)


# ---------------------------------------------------------------------------
# Pure-Python math helpers (unit-tested without bpy)
# ---------------------------------------------------------------------------

def _dot3(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _sub3(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _dist2(a: Vec2, b: Vec2) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _dist3(a: Vec3, b: Vec3) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def project_ray_to_axis_line(
    ray_origin: Vec3,
    ray_dir: Vec3,
    anchor: Vec3,
    axis_dir: Vec3,
) -> float | None:
    """Return signed parameter t along unit axis_dir from anchor closest to camera ray.

    Returns None when ray_dir and axis_dir are nearly parallel.
    """
    r_len = math.sqrt(_dot3(ray_dir, ray_dir))
    a_len = math.sqrt(_dot3(axis_dir, axis_dir))
    if r_len <= 1e-9 or a_len <= 1e-9:
        return None
    r = (ray_dir[0] / r_len, ray_dir[1] / r_len, ray_dir[2] / r_len)
    d = (axis_dir[0] / a_len, axis_dir[1] / a_len, axis_dir[2] / a_len)

    w0 = _sub3(anchor, ray_origin)
    b = _dot3(d, r)
    denom = 1.0 - b * b
    if denom <= 1e-6:
        return None
    return (b * _dot3(r, w0) - _dot3(d, w0)) / denom


def _polygon_interior_point_2d(poly: list[Vec2]) -> Vec2:
    """Return a point guaranteed to lie strictly inside a simple polygon."""
    n = len(poly)
    cx = sum(p[0] for p in poly) / max(1, n)
    cy = sum(p[1] for p in poly) / max(1, n)
    centroid = (cx, cy)
    if point_in_polygon_2d(centroid, poly, eps=EPSILON_DIST) == 1:
        return centroid
    # Fallback for concave polygons: midpoint inward offset of first edge
    poly_ccw = ensure_ccw_2d(poly)
    for i in range(n):
        a = poly_ccw[i]
        b = poly_ccw[(i + 1) % n]
        dx, dy = b[0] - a[0], b[1] - a[1]
        elen = math.hypot(dx, dy)
        if elen <= EPSILON_DIST:
            continue
        nx, ny = -dy / elen, dx / elen
        mid = (0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1]))
        for step in (0.1 * elen, 0.01 * elen, 1e-3):
            cand = (mid[0] + nx * step, mid[1] + ny * step)
            if point_in_polygon_2d(cand, poly_ccw, eps=EPSILON_DIST) == 1:
                return cand
    return centroid


def polygons_overlap_interior_2d(
    poly_a: list[Vec2],
    poly_b: list[Vec2],
    eps: float = EPSILON_DIST,
) -> bool:
    """Return True if two simple 2D polygons share positive interior area."""
    if len(poly_a) < 3 or len(poly_b) < 3:
        return False

    # Quick AABB reject
    ax0 = min(p[0] for p in poly_a)
    ax1 = max(p[0] for p in poly_a)
    ay0 = min(p[1] for p in poly_a)
    ay1 = max(p[1] for p in poly_a)
    bx0 = min(p[0] for p in poly_b)
    bx1 = max(p[0] for p in poly_b)
    by0 = min(p[1] for p in poly_b)
    by1 = max(p[1] for p in poly_b)
    if ax1 <= bx0 + eps or bx1 <= ax0 + eps or ay1 <= by0 + eps or by1 <= ay0 + eps:
        return False

    for p in poly_a:
        if point_in_polygon_2d(p, poly_b, eps=eps) == 1:
            return True
    for p in poly_b:
        if point_in_polygon_2d(p, poly_a, eps=eps) == 1:
            return True

    if point_in_polygon_2d(_polygon_interior_point_2d(poly_a), poly_b, eps=eps) == 1:
        return True
    if point_in_polygon_2d(_polygon_interior_point_2d(poly_b), poly_a, eps=eps) == 1:
        return True

    na, nb = len(poly_a), len(poly_b)
    for i in range(na):
        a1, a2 = poly_a[i], poly_a[(i + 1) % na]
        mid_a = (0.5 * (a1[0] + a2[0]), 0.5 * (a1[1] + a2[1]))
        if point_in_polygon_2d(mid_a, poly_b, eps=eps) == 1:
            return True
        for j in range(nb):
            b1, b2 = poly_b[j], poly_b[(j + 1) % nb]
            kind, t, u, _ = segment_intersection_2d(a1, a2, b1, b2, eps=eps)
            if kind == "POINT" and 1e-3 < t < 1.0 - 1e-3 and 1e-3 < u < 1.0 - 1e-3:
                return True
    for j in range(nb):
        b1, b2 = poly_b[j], poly_b[(j + 1) % nb]
        mid_b = (0.5 * (b1[0] + b2[0]), 0.5 * (b1[1] + b2[1]))
        if point_in_polygon_2d(mid_b, poly_a, eps=eps) == 1:
            return True

    return False


def _point_in_any_polygon_2d(pt: Vec2, polys: list[list[Vec2]], eps: float = EPSILON_DIST) -> bool:
    return any(point_in_polygon_2d(pt, p, eps=eps) >= 0 for p in polys)


def polygon_contained_in_union_2d(
    inner_poly: list[Vec2],
    outer_polys: list[list[Vec2]],
    eps: float = EPSILON_DIST,
) -> bool:
    """Return True if inner_poly lies inside or on the boundary of the union of outer_polys."""
    if len(inner_poly) < 3 or not outer_polys:
        return False

    inner_ccw = ensure_ccw_2d(inner_poly)
    if not _point_in_any_polygon_2d(_polygon_interior_point_2d(inner_ccw), outer_polys, eps=eps):
        return False

    n = len(inner_ccw)
    for i in range(n):
        a = inner_ccw[i]
        b = inner_ccw[(i + 1) % n]
        if not _point_in_any_polygon_2d(a, outer_polys, eps=eps):
            return False
        dx, dy = b[0] - a[0], b[1] - a[1]
        elen = math.hypot(dx, dy)
        for frac in (0.25, 0.5, 0.75):
            sample = (a[0] + dx * frac, a[1] + dy * frac)
            if not _point_in_any_polygon_2d(sample, outer_polys, eps=eps):
                return False
        if elen > eps * 10.0:
            # Check slightly inward from edge midpoint
            nx, ny = -dy / elen, dx / elen
            step = min(0.05, 0.05 * elen)
            inward_pt = (a[0] + 0.5 * dx + nx * step, a[1] + 0.5 * dy + ny * step)
            if point_in_polygon_2d(inward_pt, inner_ccw, eps=eps) == 1:
                if not _point_in_any_polygon_2d(inward_pt, outer_polys, eps=eps):
                    return False
    return True


def compute_non_parallel_plane_min_depth(
    poly_2d: list[Vec2],
    plane: LocalPlane,
    obs_origin: Vec3,
    obs_normal: Vec3,
    push_dir: Vec3,
    obs_poly_2d: list[Vec2] | None = None,
    eps: float = EPSILON_DIST,
) -> float | None:
    """Compute smallest positive depth along push_dir from poly_2d to an obstructing plane."""
    denom = _dot3(push_dir, obs_normal)
    if abs(denom) <= 1e-6:
        return None

    depths: list[float] = []
    for u, v in poly_2d:
        p3 = plane.to_3d(u, v)
        t = _dot3(_sub3(obs_origin, p3), obs_normal) / denom
        if t > eps:
            depths.append(t)

    if obs_poly_2d:
        for ou, ov in obs_poly_2d:
            if point_in_polygon_2d((ou, ov), poly_2d, eps=eps) >= 0:
                p3 = plane.to_3d(ou, ov)
                t = _dot3(_sub3(obs_origin, p3), obs_normal) / denom
                if t > eps:
                    depths.append(t)

    return min(depths) if depths else None


# ---------------------------------------------------------------------------
# BMesh topology inspection & limits
# ---------------------------------------------------------------------------

def _face_poly_2d(face, plane: LocalPlane) -> list[Vec2]:
    return [plane.to_2d((v.co.x, v.co.y, v.co.z)) for v in face.verts]


def _has_coplanar_neighbor(face) -> bool:
    n_f = face.normal.normalized()
    for edge in face.edges:
        for other in edge.link_faces:
            if other != face and other.is_valid and other.normal.normalized().dot(n_f) > 1.0 - 1e-3:
                return True
    return False


def _is_pure_perpendicular_island(face) -> bool:
    """True when face has no coplanar neighbors and all vertex-incident faces are perpendicular."""
    if _has_coplanar_neighbor(face):
        return False
    n_f = face.normal.normalized()
    for edge in face.edges:
        if len(edge.link_faces) != 2:
            return False
    for v in face.verts:
        for other in v.link_faces:
            if other == face or not other.is_valid:
                continue
            if abs(other.normal.normalized().dot(n_f)) > 1e-3:
                return False
    return True


def _is_isolated_2d_face(face) -> bool:
    return all(e.is_valid and len(e.link_faces) == 1 for e in face.edges)


def analyze_push_pull_limits(bm, face) -> PushPullLimit:
    """Analyze inward push limits along -face.normal (through-cut or obstruction)."""
    if face is None or not face.is_valid or len(face.verts) < 3:
        return PushPullLimit()

    face.normal_update()
    plane_f = LocalPlane.from_bmesh_face(face)
    n_f = face.normal.normalized()
    push_dir = (-float(n_f.x), -float(n_f.y), -float(n_f.z))
    origin_f = plane_f.origin
    poly_f_2d = ensure_ccw_2d(_face_poly_2d(face, plane_f))
    area_f = abs(polygon_signed_area_2d(poly_f_2d))

    # Group parallel opposing faces by depth (within THROUGH_CUT_TOL)
    parallel_groups: list[tuple[float, list, list[list[Vec2]]]] = []
    min_obstruct_depth = float("inf")

    bm.faces.ensure_lookup_table()
    for other in bm.faces:
        if not other.is_valid or other == face:
            continue
        other.normal_update()
        n_o = other.normal.normalized()
        dot_n = float(n_f.dot(n_o))

        # Ignore side walls perpendicular to face
        if abs(dot_n) <= 1e-4:
            continue

        # Ignore faces coplanar with face
        if dot_n > 1.0 - 1e-3 and all(plane_f.is_coplanar((v.co.x, v.co.y, v.co.z), eps=THROUGH_CUT_TOL) for v in other.verts):
            continue

        poly_o_2d = ensure_ccw_2d(_face_poly_2d(other, plane_f))
        if not polygons_overlap_interior_2d(poly_f_2d, poly_o_2d, eps=EPSILON_DIST):
            continue

        if dot_n < -0.9999:
            v0 = other.verts[0].co
            h = _dot3((float(v0.x) - origin_f[0], float(v0.y) - origin_f[1], float(v0.z) - origin_f[2]), push_dir)
            if h <= EPSILON_DIST:
                continue
            placed = False
            for idx, (gh, gfaces, gpolys) in enumerate(parallel_groups):
                if abs(gh - h) <= THROUGH_CUT_TOL:
                    gfaces.append(other)
                    gpolys.append(poly_o_2d)
                    placed = True
                    break
            if not placed:
                parallel_groups.append((h, [other], [poly_o_2d]))
        else:
            v0 = other.verts[0].co
            obs_origin = (float(v0.x), float(v0.y), float(v0.z))
            obs_normal = (float(n_o.x), float(n_o.y), float(n_o.z))
            d_obs = compute_non_parallel_plane_min_depth(
                poly_f_2d,
                plane_f,
                obs_origin,
                obs_normal,
                push_dir,
                obs_poly_2d=poly_o_2d,
                eps=EPSILON_DIST,
            )
            if d_obs is not None and d_obs < min_obstruct_depth:
                min_obstruct_depth = d_obs

    parallel_groups.sort(key=lambda item: item[0])
    has_coplanar = _has_coplanar_neighbor(face)

    if parallel_groups:
        nearest_h, nearest_faces, nearest_polys = parallel_groups[0]
        if nearest_h < min_obstruct_depth - THROUGH_CUT_TOL:
            contained = polygon_contained_in_union_2d(poly_f_2d, nearest_polys, eps=EPSILON_DIST)
            opp_area = sum(abs(polygon_signed_area_2d(p)) for p in nearest_polys)
            # Only perform through-cut if face is a sub-region or opposing union is strictly larger
            # (pushing the full top face of a standalone box down to the bottom would collapse the solid)
            if contained and (has_coplanar or opp_area > area_f + EPSILON_AREA):
                return PushPullLimit(
                    max_inward_depth=nearest_h,
                    is_through_cut=True,
                    through_cut_depth=nearest_h,
                    opposing_faces=nearest_faces,
                    reason="THROUGH_CUT",
                )
            return PushPullLimit(
                max_inward_depth=nearest_h,
                is_through_cut=False,
                through_cut_depth=None,
                opposing_faces=nearest_faces,
                reason="LIMIT_MIN_THICKNESS",
            )

    if min_obstruct_depth < float("inf"):
        return PushPullLimit(
            max_inward_depth=min_obstruct_depth,
            is_through_cut=False,
            through_cut_depth=None,
            opposing_faces=[],
            reason="LIMIT_OBSTRUCTION",
        )

    return PushPullLimit()


# ---------------------------------------------------------------------------
# Ring extraction & harmonization for Through-Cut
# ---------------------------------------------------------------------------

def _extract_ordered_boundary_verts(faces: list, plane: LocalPlane) -> list:
    """Extract the single CCW boundary vertex loop enclosing a set of coplanar faces."""
    face_set = {f for f in faces if f.is_valid}
    boundary_edges = []
    for f in face_set:
        for e in f.edges:
            if not e.is_valid:
                continue
            in_set = sum(1 for lf in e.link_faces if lf in face_set)
            if in_set == 1:
                boundary_edges.append(e)

    if not boundary_edges:
        return []

    adj: dict[object, list] = {}
    for e in boundary_edges:
        v0, v1 = e.verts[0], e.verts[1]
        adj.setdefault(v0, []).append(v1)
        adj.setdefault(v1, []).append(v0)

    start = boundary_edges[0].verts[0]
    ring = [start]
    prev = None
    curr = start
    max_steps = len(boundary_edges) + 4
    for _ in range(max_steps):
        nbrs = adj.get(curr, [])
        nxt = None
        for cand in nbrs:
            if cand != prev:
                nxt = cand
                break
        if nxt is None or nxt == start:
            break
        ring.append(nxt)
        prev, curr = curr, nxt

    pts_2d = [plane.to_2d((v.co.x, v.co.y, v.co.z)) for v in ring]
    if polygon_signed_area_2d(pts_2d) < 0.0:
        ring.reverse()
    return ring


def _insert_extra_ring_points(bm, face_or_faces: list, target_pts_3d: list[Vec3], plane: LocalPlane) -> list:
    """Split boundary edges of face_or_faces at any target_pts_3d lying on their interior."""
    target_2d = [plane.to_2d(p) for p in target_pts_3d]
    face_set = {f for f in face_or_faces if f.is_valid}
    edges_to_check = []
    seen = set()
    for f in face_set:
        for e in f.edges:
            if e.is_valid and e not in seen:
                seen.add(e)
                in_set = sum(1 for lf in e.link_faces if lf in face_set)
                if in_set == 1:
                    edges_to_check.append(e)

    for e in edges_to_check:
        if not e.is_valid:
            continue
        _split_edge_at_2d_points(bm, e, target_2d, plane, eps=EPSILON_DIST * 2.0)

    return _extract_ordered_boundary_verts(list(face_set), plane)


def _match_rings_1_to_1(top_ring: list, bot_ring: list, plane: LocalPlane, push_dir: Vec3, depth: float) -> list[tuple[object, object]]:
    """Pair top_ring and bot_ring vertices 1-to-1 in cyclic order."""
    if len(top_ring) != len(bot_ring):
        raise RuntimeError(f"Through-cut ring mismatch: top={len(top_ring)}, bot={len(bot_ring)}")
    if not top_ring:
        return []

    n = len(top_ring)
    # Find best rotation + orientation matching projected positions
    t0_2d = plane.to_2d((top_ring[0].co.x, top_ring[0].co.y, top_ring[0].co.z))
    best_idx = 0
    best_d = float("inf")
    for j, bv in enumerate(bot_ring):
        b_2d = plane.to_2d((bv.co.x, bv.co.y, bv.co.z))
        d = _dist2(t0_2d, b_2d)
        if d < best_d:
            best_d = d
            best_idx = j

    # Check forward vs reverse alignment at step 1
    b_fwd = bot_ring[(best_idx + 1) % n]
    b_rev = bot_ring[(best_idx - 1) % n]
    t1_2d = plane.to_2d((top_ring[1 % n].co.x, top_ring[1 % n].co.y, top_ring[1 % n].co.z))
    d_fwd = _dist2(t1_2d, plane.to_2d((b_fwd.co.x, b_fwd.co.y, b_fwd.co.z)))
    d_rev = _dist2(t1_2d, plane.to_2d((b_rev.co.x, b_rev.co.y, b_rev.co.z)))
    step = 1 if d_fwd <= d_rev else -1

    pairs = []
    for i in range(n):
        tv = top_ring[i]
        bv = bot_ring[(best_idx + i * step) % n]
        pairs.append((tv, bv))
    return pairs


def _split_perp_wall_and_remove_swept(
    bm,
    perp_face,
    v0_co: Vec3,
    v1_co: Vec3,
    push_dir: Vec3,
    depth: float,
) -> None:
    """Split a perpendicular side wall by a swept quad and remove the swept inner face."""
    if not perp_face.is_valid:
        return
    p0 = v0_co
    p1 = v1_co
    p2 = (v1_co[0] + push_dir[0] * depth, v1_co[1] + push_dir[1] * depth, v1_co[2] + push_dir[2] * depth)
    p3 = (v0_co[0] + push_dir[0] * depth, v0_co[1] + push_dir[1] * depth, v0_co[2] + push_dir[2] * depth)
    wall_plane = LocalPlane.from_bmesh_face(perp_face)
    res = auto_split_closed_loop(bm, [p0, p1, p2, p3], wall_plane, sanitize=False)
    for f in res.inner_faces:
        if f.is_valid:
            bm.faces.remove(f)


# ---------------------------------------------------------------------------
# Through-Cut and Step Inward execution
# ---------------------------------------------------------------------------

def _execute_through_cut(bm, face, depth: float, limit: PushPullLimit) -> PushPullResult:
    """Cut a clean manifold through-hole from face to opposing parallel face(s)."""
    from mathutils import Vector

    face.normal_update()
    n_f = face.normal.normalized()
    push_dir = (-float(n_f.x), -float(n_f.y), -float(n_f.z))
    plane_f = LocalPlane.from_bmesh_face(face)

    # Record per-edge adjacency before modifying topology
    edge_records: list[tuple[Vec3, Vec3, bool, object | None]] = []
    for loop in face.loops:
        e = loop.edge
        v0 = loop.vert
        v1 = loop.link_loop_next.vert
        other_faces = [lf for lf in e.link_faces if lf != face and lf.is_valid]
        is_coplanar = False
        perp_face = None
        if other_faces:
            other = other_faces[0]
            other.normal_update()
            dot_o = float(other.normal.normalized().dot(n_f))
            if dot_o > 1.0 - 1e-3:
                is_coplanar = True
            elif abs(dot_o) <= 1e-3:
                perp_face = other
        edge_records.append((
            (float(v0.co.x), float(v0.co.y), float(v0.co.z)),
            (float(v1.co.x), float(v1.co.y), float(v1.co.z)),
            is_coplanar,
            perp_face,
        ))

    top_pts = [(float(v.co.x), float(v.co.y), float(v.co.z)) for v in face.verts]
    bot_pts = [
        (p[0] + push_dir[0] * depth, p[1] + push_dir[1] * depth, p[2] + push_dir[2] * depth)
        for p in top_pts
    ]

    # Pick valid opposing face for plane construction
    opp_valid = [f for f in limit.opposing_faces if f.is_valid]
    if not opp_valid:
        raise RuntimeError("No valid opposing face for through-cut")
    plane_opp = LocalPlane.from_bmesh_face(opp_valid[0])

    # 1. Split opposing face(s) by projected bottom loop
    res_opp = auto_split_closed_loop(bm, bot_pts, plane_opp, sanitize=False)
    if not res_opp.inner_faces:
        raise RuntimeError("Through-cut failed to split opposing face")

    # 2. Split any perpendicular side walls touched by face edges (open slot / notch through-cut)
    for v0_co, v1_co, is_cop, perp_face in edge_records:
        if not is_cop and perp_face is not None:
            _split_perp_wall_and_remove_swept(bm, perp_face, v0_co, v1_co, push_dir, depth)

    # 3. Harmonize top ring and bottom inner ring vertices 1-to-1
    opp_inner = [f for f in res_opp.inner_faces if f.is_valid]
    bot_ring_raw = _extract_ordered_boundary_verts(opp_inner, plane_f)
    top_ring = _insert_extra_ring_points(
        bm,
        [face],
        [(float(v.co.x), float(v.co.y), float(v.co.z)) for v in bot_ring_raw],
        plane_f,
    )
    bot_ring = _insert_extra_ring_points(
        bm,
        opp_inner,
        [(float(v.co.x), float(v.co.y), float(v.co.z)) for v in top_ring],
        plane_f,
    )

    # Record which top edges were originally perpendicular-wall edges (already bridged by wall split)
    perp_edge_mids: list[Vec2] = [
        plane_f.to_2d((0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1]), 0.5 * (a[2] + b[2])))
        for a, b, is_cop, pf in edge_records
        if not is_cop and pf is not None
    ]

    def _is_perp_edge_segment(va, vb) -> bool:
        if not perp_edge_mids:
            return False
        mid2 = plane_f.to_2d((0.5 * (va.co.x + vb.co.x), 0.5 * (va.co.y + vb.co.y), 0.5 * (va.co.z + vb.co.z)))
        for pm in perp_edge_mids:
            # Check distance to any perp_edge_record segment
            pass
        for a, b, is_cop, pf in edge_records:
            if is_cop or pf is None:
                continue
            a2 = plane_f.to_2d(a)
            b2 = plane_f.to_2d(b)
            from .plane import point_on_segment_2d
            if point_on_segment_2d(mid2, a2, b2, eps=EPSILON_DIST * 5.0):
                return True
        return False

    pairs = _match_rings_1_to_1(top_ring, bot_ring, plane_f, push_dir, depth)

    # 4. Collect internal edges/verts inside opp_inner before deleting faces
    opp_inner_set = set(opp_inner)
    opp_internal_edges = [
        e
        for f in opp_inner
        for e in f.edges
        if e.is_valid and all(lf in opp_inner_set for lf in e.link_faces)
    ]

    if face.is_valid:
        bm.faces.remove(face)
    for f in opp_inner:
        if f.is_valid:
            bm.faces.remove(f)
    for e in set(opp_internal_edges):
        if e.is_valid and len(e.link_faces) == 0:
            bm.edges.remove(e)

    # 5. Stitch tunnel side quads
    tunnel_faces: list = []
    n_p = len(pairs)
    for i in range(n_p):
        t0, b0 = pairs[i]
        t1, b1 = pairs[(i + 1) % n_p]
        if _is_perp_edge_segment(t0, t1):
            continue
        if len({t0, t1, b1, b0}) < 4:
            continue
        try:
            qf = bm.faces.new([t0, t1, b1, b0])
            tunnel_faces.append(qf)
        except ValueError:
            pass

    status = sanitize_bmesh(bm, preserve_open_wires=False, recalc_normals_if_closed=True)
    active = [f for f in tunnel_faces if f.is_valid]
    return PushPullResult(
        mode="THROUGH_CUT",
        requested_distance=-depth,
        actual_distance=-depth,
        clamped=False,
        did_through_cut=True,
        limit_reason="THROUGH_CUT",
        active_faces=active,
        manifold_status=status,
    )


def _execute_step_inward(bm, face, depth: float) -> PushPullResult:
    """Push a face that mixes coplanar edges and perpendicular outer walls inward (step/notch)."""
    face.normal_update()
    n_f = face.normal.normalized()
    push_dir = (-float(n_f.x), -float(n_f.y), -float(n_f.z))
    plane_f = LocalPlane.from_bmesh_face(face)

    edge_records: list[tuple[Vec3, Vec3, bool, object | None]] = []
    for loop in face.loops:
        e = loop.edge
        v0 = loop.vert
        v1 = loop.link_loop_next.vert
        other_faces = [lf for lf in e.link_faces if lf != face and lf.is_valid]
        is_coplanar = False
        perp_face = None
        if other_faces:
            other = other_faces[0]
            other.normal_update()
            dot_o = float(other.normal.normalized().dot(n_f))
            if dot_o > 1.0 - 1e-3:
                is_coplanar = True
            elif abs(dot_o) <= 1e-3:
                perp_face = other
        edge_records.append((
            (float(v0.co.x), float(v0.co.y), float(v0.co.z)),
            (float(v1.co.x), float(v1.co.y), float(v1.co.z)),
            is_coplanar,
            perp_face,
        ))

    top_pts = [(float(v.co.x), float(v.co.y), float(v.co.z)) for v in face.verts]

    # Split perpendicular outer walls and delete swept upper strip
    for v0_co, v1_co, is_cop, perp_face in edge_records:
        if not is_cop and perp_face is not None:
            _split_perp_wall_and_remove_swept(bm, perp_face, v0_co, v1_co, push_dir, depth)

    if face.is_valid:
        bm.faces.remove(face)

    def get_or_new_vert(co: Vec3):
        bm.verts.ensure_lookup_table()
        for v in bm.verts:
            if v.is_valid and _dist3((v.co.x, v.co.y, v.co.z), co) <= EPSILON_DIST:
                return v
        return bm.verts.new(co)

    bot_pts = [
        (p[0] + push_dir[0] * depth, p[1] + push_dir[1] * depth, p[2] + push_dir[2] * depth)
        for p in top_pts
    ]
    bot_verts = [get_or_new_vert(p) for p in bot_pts]
    created: list = []
    try:
        floor_f = bm.faces.new(bot_verts)
        created.append(floor_f)
    except ValueError:
        floor_f = None

    # Create step walls only along edges that were coplanar
    for v0_co, v1_co, is_cop, _perp in edge_records:
        if not is_cop:
            continue
        t0 = get_or_new_vert(v0_co)
        t1 = get_or_new_vert(v1_co)
        b0 = get_or_new_vert((v0_co[0] + push_dir[0] * depth, v0_co[1] + push_dir[1] * depth, v0_co[2] + push_dir[2] * depth))
        b1 = get_or_new_vert((v1_co[0] + push_dir[0] * depth, v1_co[1] + push_dir[1] * depth, v1_co[2] + push_dir[2] * depth))
        if len({t0, t1, b1, b0}) == 4:
            try:
                created.append(bm.faces.new([t0, t1, b1, b0]))
            except ValueError:
                pass

    status = sanitize_bmesh(bm, preserve_open_wires=False, recalc_normals_if_closed=True)
    active = [floor_f] if (floor_f is not None and floor_f.is_valid) else [f for f in created if f.is_valid]
    return PushPullResult(
        mode="STEP_INWARD",
        requested_distance=-depth,
        actual_distance=-depth,
        clamped=False,
        did_through_cut=False,
        limit_reason="NONE",
        active_faces=active,
        manifold_status=status,
    )


# ---------------------------------------------------------------------------
# Public Push-Pull Entry Point
# ---------------------------------------------------------------------------

def push_pull_face(
    bm,
    face,
    distance: float,
    new_section: bool = False,
    allow_through_cut: bool = True,
    prevent_self_intersection: bool = True,
    sanitize: bool = True,
) -> PushPullResult:
    """Apply SketchUp-style Push-Pull to a BMFace along its normal (RF-06.1).

    - distance > 0: pull outward along face.normal
    - distance < 0: push inward along -face.normal (pocket, step, or automatic through-cut)
    - new_section=True: create a split edge loop at the base even on unconstrained faces
    """
    import bmesh

    if face is None or not face.is_valid:
        raise ValueError("Invalid target face for Push-Pull")

    face.normal_update()
    n_f = face.normal.normalized().copy()

    if abs(distance) <= EPSILON_DIST:
        status = sanitize_bmesh(bm, preserve_open_wires=False) if sanitize else {}
        return PushPullResult(
            mode="NOOP",
            requested_distance=float(distance),
            actual_distance=0.0,
            active_faces=[face] if face.is_valid else [],
            manifold_status=status,
        )

    # Case 1: Isolated 2D face -> extrude into closed watertight 3D solid
    if _is_isolated_2d_face(face):
        res = bmesh.ops.extrude_face_region(bm, geom=[face])
        new_verts = [g for g in res["geom"] if isinstance(g, bmesh.types.BMVert)]
        new_faces = [g for g in res["geom"] if isinstance(g, bmesh.types.BMFace)]
        bmesh.ops.translate(bm, verts=new_verts, vec=n_f * float(distance))
        status = sanitize_bmesh(bm, preserve_open_wires=False, recalc_normals_if_closed=True) if sanitize else {}
        active = [f for f in new_faces if f.is_valid]
        return PushPullResult(
            mode="ISOLATED_2D",
            requested_distance=float(distance),
            actual_distance=float(distance),
            active_faces=active,
            manifold_status=status,
        )

    # Case 2: Pushing inward (distance < 0)
    if distance < 0.0:
        req_depth = abs(float(distance))
        limit = analyze_push_pull_limits(bm, face)
        clamped = False
        limit_reason = "NONE"

        if allow_through_cut and limit.is_through_cut and limit.through_cut_depth is not None:
            if req_depth >= limit.through_cut_depth - THROUGH_CUT_TOL:
                res = _execute_through_cut(bm, face, limit.through_cut_depth, limit)
                res.requested_distance = float(distance)
                res.clamped = req_depth > limit.through_cut_depth + THROUGH_CUT_TOL
                return res

        depth = req_depth
        if prevent_self_intersection and limit.max_inward_depth is not None:
            if depth >= limit.max_inward_depth - EPSILON_DIST:
                safe_margin = max(THROUGH_CUT_TOL, EPSILON_DIST * 10.0)
                depth = max(0.0, limit.max_inward_depth - safe_margin)
                clamped = True
                limit_reason = limit.reason
                if depth <= EPSILON_DIST:
                    status = sanitize_bmesh(bm, preserve_open_wires=False) if sanitize else {}
                    return PushPullResult(
                        mode="NOOP",
                        requested_distance=float(distance),
                        actual_distance=0.0,
                        clamped=True,
                        limit_reason=limit_reason,
                        active_faces=[face] if face.is_valid else [],
                        manifold_status=status,
                    )

        actual_dist = -depth

        if not new_section and _is_pure_perpendicular_island(face):
            bmesh.ops.translate(bm, verts=list(face.verts), vec=n_f * actual_dist)
            status = sanitize_bmesh(bm, preserve_open_wires=False, recalc_normals_if_closed=True) if sanitize else {}
            return PushPullResult(
                mode="SLIDE",
                requested_distance=float(distance),
                actual_distance=actual_dist,
                clamped=clamped,
                limit_reason=limit_reason,
                active_faces=[face] if face.is_valid else [],
                manifold_status=status,
            )

        has_coplanar = _has_coplanar_neighbor(face)
        has_perp_neighbor = any(
            abs(other.normal.normalized().dot(n_f)) <= 1e-3
            for e in face.edges
            for other in e.link_faces
            if other != face and other.is_valid
        )
        if not new_section and has_coplanar and has_perp_neighbor:
            res = _execute_step_inward(bm, face, depth)
            res.requested_distance = float(distance)
            res.clamped = clamped
            res.limit_reason = limit_reason
            return res

        # Interior pocket (or new_section inward): extrude_face_region + remove original face
        res = bmesh.ops.extrude_face_region(bm, geom=[face])
        new_verts = [g for g in res["geom"] if isinstance(g, bmesh.types.BMVert)]
        new_faces = [g for g in res["geom"] if isinstance(g, bmesh.types.BMFace)]
        bmesh.ops.translate(bm, verts=new_verts, vec=n_f * actual_dist)
        if face.is_valid:
            bm.faces.remove(face)
        status = sanitize_bmesh(bm, preserve_open_wires=False, recalc_normals_if_closed=True) if sanitize else {}
        return PushPullResult(
            mode="POCKET",
            requested_distance=float(distance),
            actual_distance=actual_dist,
            clamped=clamped,
            limit_reason=limit_reason,
            active_faces=[f for f in new_faces if f.is_valid],
            manifold_status=status,
        )

    # Case 3: Pulling outward (distance > 0)
    if not new_section and _is_pure_perpendicular_island(face):
        bmesh.ops.translate(bm, verts=list(face.verts), vec=n_f * float(distance))
        status = sanitize_bmesh(bm, preserve_open_wires=False, recalc_normals_if_closed=True) if sanitize else {}
        return PushPullResult(
            mode="SLIDE",
            requested_distance=float(distance),
            actual_distance=float(distance),
            active_faces=[face] if face.is_valid else [],
            manifold_status=status,
        )

    # Extrude outward (sub-face or new_section=True) and delete original internal face
    res = bmesh.ops.extrude_face_region(bm, geom=[face])
    new_verts = [g for g in res["geom"] if isinstance(g, bmesh.types.BMVert)]
    new_faces = [g for g in res["geom"] if isinstance(g, bmesh.types.BMFace)]
    bmesh.ops.translate(bm, verts=new_verts, vec=n_f * float(distance))
    if face.is_valid:
        bm.faces.remove(face)
    status = sanitize_bmesh(bm, preserve_open_wires=False, recalc_normals_if_closed=True) if sanitize else {}
    return PushPullResult(
        mode="EXTRUDE",
        requested_distance=float(distance),
        actual_distance=float(distance),
        active_faces=[f for f in new_faces if f.is_valid],
        manifold_status=status,
    )
