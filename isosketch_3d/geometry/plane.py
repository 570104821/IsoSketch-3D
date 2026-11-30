# SPDX-License-Identifier: GPL-3.0-or-later
"""Pure-Python 2D local face coordinate system, intersections, bridges, and offset math."""

from __future__ import annotations

import math
from dataclasses import dataclass

from ..constants import EPSILON_AREA, EPSILON_DIST

Vec3 = tuple[float, float, float]
Vec2 = tuple[float, float]


def _sub3(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] - b[0], a[1] - b[1], a[2] - b[2])


def _add3(a: Vec3, b: Vec3) -> Vec3:
    return (a[0] + b[0], a[1] + b[1], a[2] + b[2])


def _scale3(a: Vec3, s: float) -> Vec3:
    return (a[0] * s, a[1] * s, a[2] * s)


def _dot3(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross3(a: Vec3, b: Vec3) -> Vec3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


def _norm3(a: Vec3) -> float:
    return math.sqrt(a[0] * a[0] + a[1] * a[1] + a[2] * a[2])


def _normalize3(a: Vec3) -> Vec3:
    n = _norm3(a)
    if n <= 1e-12:
        raise ValueError("Cannot normalize zero-length vector")
    return (a[0] / n, a[1] / n, a[2] / n)


def _dist2(a: Vec2, b: Vec2) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _cross2(a: Vec2, b: Vec2) -> float:
    return a[0] * b[1] - a[1] * b[0]


def _orient2(a: Vec2, b: Vec2, c: Vec2) -> float:
    return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])


@dataclass(frozen=True)
class LocalPlane:
    """Orthonormal 2D coordinate plane embedded in 3D space."""

    origin: Vec3
    u_axis: Vec3
    v_axis: Vec3
    normal: Vec3

    @classmethod
    def world_xy(cls, z: float = 0.0) -> LocalPlane:
        """Return world XY plane at height z (in mm)."""
        return cls(
            origin=(0.0, 0.0, float(z)),
            u_axis=(1.0, 0.0, 0.0),
            v_axis=(0.0, 1.0, 0.0),
            normal=(0.0, 0.0, 1.0),
        )

    @classmethod
    def from_origin_and_normal(
        cls,
        origin: Vec3,
        normal: Vec3,
        ref_axis: Vec3 | None = None,
    ) -> LocalPlane:
        """Build orthonormal right-handed plane (u, v, n) from origin and normal."""
        n = _normalize3((float(normal[0]), float(normal[1]), float(normal[2])))
        orig = (float(origin[0]), float(origin[1]), float(origin[2]))

        u_cand: Vec3 | None = None
        if ref_axis is not None:
            proj = _sub3(ref_axis, _scale3(n, _dot3(ref_axis, n)))
            if _norm3(proj) > 1e-6:
                u_cand = _normalize3(proj)

        if u_cand is None:
            if abs(n[2]) > 0.999:
                # Horizontal face: align U to world +X (or -X if downward)
                u_cand = (1.0, 0.0, 0.0) if n[2] >= 0.0 else (-1.0, 0.0, 0.0)
                proj = _sub3(u_cand, _scale3(n, _dot3(u_cand, n)))
                u_cand = _normalize3(proj)
            else:
                # Tilted or vertical face: horizontal tangent cross((0,0,1), n) or cross(n, (0,0,1))
                horiz = _cross3((0.0, 0.0, 1.0), n)
                if _norm3(horiz) <= 1e-6:
                    horiz = _cross3((0.0, 1.0, 0.0), n)
                u_cand = _normalize3(horiz)

        v_axis = _normalize3(_cross3(n, u_cand))
        u_axis = _normalize3(_cross3(v_axis, n))
        return cls(origin=orig, u_axis=u_axis, v_axis=v_axis, normal=n)

    @classmethod
    def from_bmesh_face(cls, face, matrix_world=None) -> LocalPlane:
        """Construct LocalPlane from a BMFace (optionally transformed by matrix_world)."""
        if matrix_world is not None:
            origin_v = matrix_world @ face.calc_center_median()
            normal_mat = matrix_world.to_3x3().inverted_safe().transposed()
            normal_v = (normal_mat @ face.normal).normalized()
            ref = None
            if len(face.verts) >= 2:
                edge_v = (matrix_world @ face.verts[1].co) - (matrix_world @ face.verts[0].co)
                if edge_v.length > 1e-6:
                    ref = (float(edge_v.x), float(edge_v.y), float(edge_v.z))
            return cls.from_origin_and_normal(
                (float(origin_v.x), float(origin_v.y), float(origin_v.z)),
                (float(normal_v.x), float(normal_v.y), float(normal_v.z)),
                ref_axis=ref,
            )

        center = face.calc_center_median()
        normal = face.normal
        ref = None
        if len(face.verts) >= 2:
            edge_v = face.verts[1].co - face.verts[0].co
            if edge_v.length > 1e-6:
                ref = (float(edge_v.x), float(edge_v.y), float(edge_v.z))
        return cls.from_origin_and_normal(
            (float(center.x), float(center.y), float(center.z)),
            (float(normal.x), float(normal.y), float(normal.z)),
            ref_axis=ref,
        )

    def to_2d(self, point_3d: Vec3) -> Vec2:
        """Project 3D point onto plane local (u, v) coordinates."""
        d = _sub3((float(point_3d[0]), float(point_3d[1]), float(point_3d[2])), self.origin)
        return (_dot3(d, self.u_axis), _dot3(d, self.v_axis))

    def to_3d(self, u: float, v: float) -> Vec3:
        """Lift local (u, v) coordinates back to 3D point on the plane."""
        return (
            self.origin[0] + self.u_axis[0] * u + self.v_axis[0] * v,
            self.origin[1] + self.u_axis[1] * u + self.v_axis[1] * v,
            self.origin[2] + self.u_axis[2] * u + self.v_axis[2] * v,
        )

    def signed_distance(self, point_3d: Vec3) -> float:
        """Signed orthogonal distance from point_3d to the plane."""
        d = _sub3((float(point_3d[0]), float(point_3d[1]), float(point_3d[2])), self.origin)
        return _dot3(d, self.normal)

    def project_point(self, point_3d: Vec3) -> Vec3:
        """Orthogonally project point_3d onto this plane."""
        dist = self.signed_distance(point_3d)
        return _sub3((float(point_3d[0]), float(point_3d[1]), float(point_3d[2])), _scale3(self.normal, dist))

    def is_coplanar(self, point_3d: Vec3, eps: float = EPSILON_DIST) -> bool:
        """Return True if point_3d lies within eps of the plane."""
        return abs(self.signed_distance(point_3d)) <= eps

    def intersect_ray(self, ray_origin: Vec3, ray_dir: Vec3, eps: float = 1e-8) -> Vec3 | None:
        """Intersect a 3D ray with this plane; returns None if parallel or behind ray origin."""
        denom = _dot3(ray_dir, self.normal)
        if abs(denom) <= eps:
            return None
        diff = _sub3(self.origin, ray_origin)
        t = _dot3(diff, self.normal) / denom
        if t < 0.0:
            return None
        return _add3(ray_origin, _scale3(ray_dir, t))


def polygon_signed_area_2d(pts: list[Vec2]) -> float:
    """Compute signed area of a 2D polygon via shoelace formula (> 0 is CCW)."""
    n = len(pts)
    if n < 3:
        return 0.0
    area2 = 0.0
    for i in range(n):
        x1, y1 = pts[i]
        x2, y2 = pts[(i + 1) % n]
        area2 += x1 * y2 - x2 * y1
    return 0.5 * area2


def ensure_ccw_2d(pts: list[Vec2]) -> list[Vec2]:
    """Return a copy of polygon vertices ordered counter-clockwise."""
    if polygon_signed_area_2d(pts) < 0.0:
        return list(reversed(pts))
    return list(pts)


def point_on_segment_2d(p: Vec2, a: Vec2, b: Vec2, eps: float = EPSILON_DIST) -> bool:
    """Return True if 2D point p lies on closed segment ab within eps."""
    abx = b[0] - a[0]
    aby = b[1] - a[1]
    len_sq = abx * abx + aby * aby
    if len_sq <= eps * eps:
        return _dist2(p, a) <= eps
    cross = abs((p[0] - a[0]) * aby - (p[1] - a[1]) * abx)
    if cross / math.sqrt(len_sq) > eps:
        return False
    dot = (p[0] - a[0]) * abx + (p[1] - a[1]) * aby
    if dot < -eps * math.sqrt(len_sq):
        return False
    if dot > len_sq + eps * math.sqrt(len_sq):
        return False
    return True


def point_in_polygon_2d(p: Vec2, poly: list[Vec2], eps: float = EPSILON_DIST) -> int:
    """Classify 2D point p relative to polygon poly: 1=inside, 0=boundary, -1=outside."""
    n = len(poly)
    if n < 3:
        return -1
    for i in range(n):
        if point_on_segment_2d(p, poly[i], poly[(i + 1) % n], eps=eps):
            return 0

    inside = False
    px, py = p
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if (y1 > py) != (y2 > py):
            x_int = x1 + (py - y1) * (x2 - x1) / (y2 - y1)
            if px < x_int:
                inside = not inside
    return 1 if inside else -1


def segment_intersection_2d(
    a1: Vec2,
    a2: Vec2,
    b1: Vec2,
    b2: Vec2,
    eps: float = EPSILON_DIST,
) -> tuple[str, float, float, Vec2 | None]:
    """Intersect 2D closed segments a1-a2 and b1-b2.

    Returns (kind, t_a, t_b, point) where kind is 'NONE', 'POINT', or 'OVERLAP'.
    """
    r = (a2[0] - a1[0], a2[1] - a1[1])
    s = (b2[0] - b1[0], b2[1] - b1[1])
    r_len = math.hypot(r[0], r[1])
    s_len = math.hypot(s[0], s[1])
    if r_len <= eps or s_len <= eps:
        return ("NONE", 0.0, 0.0, None)

    # Bounding box quick reject
    if (
        max(a1[0], a2[0]) + eps < min(b1[0], b2[0])
        or max(b1[0], b2[0]) + eps < min(a1[0], a2[0])
        or max(a1[1], a2[1]) + eps < min(b1[1], b2[1])
        or max(b1[1], b2[1]) + eps < min(a1[1], a2[1])
    ):
        return ("NONE", 0.0, 0.0, None)

    rxs = _cross2(r, s)
    qp = (b1[0] - a1[0], b1[1] - a1[1])
    qpxr = _cross2(qp, r)

    # Tolerance normalized by segment lengths so collinear/parallel test is scale-invariant
    if abs(rxs) <= eps * max(r_len, s_len) * 1e-2:
        # Parallel or collinear
        if abs(qpxr) > eps * r_len:
            return ("NONE", 0.0, 0.0, None)
        rr = r[0] * r[0] + r[1] * r[1]
        t0 = ((b1[0] - a1[0]) * r[0] + (b1[1] - a1[1]) * r[1]) / rr
        t1 = ((b2[0] - a1[0]) * r[0] + (b2[1] - a1[1]) * r[1]) / rr
        tmin, tmax = min(t0, t1), max(t0, t1)
        t_tol = eps / r_len
        lo = max(0.0, tmin)
        hi = min(1.0, tmax)
        if hi < lo - t_tol:
            return ("NONE", 0.0, 0.0, None)
        if abs(hi - lo) <= t_tol:
            t_clamp = min(1.0, max(0.0, 0.5 * (lo + hi)))
            pt = (a1[0] + r[0] * t_clamp, a1[1] + r[1] * t_clamp)
            u_val = _dist2(pt, b1) / s_len
            return ("POINT", t_clamp, min(1.0, max(0.0, u_val)), pt)
        pt_mid = (a1[0] + r[0] * (0.5 * (lo + hi)), a1[1] + r[1] * (0.5 * (lo + hi)))
        return ("OVERLAP", lo, hi, pt_mid)

    t = _cross2(qp, s) / rxs
    u = qpxr / rxs
    t_tol = eps / r_len
    u_tol = eps / s_len
    if -t_tol <= t <= 1.0 + t_tol and -u_tol <= u <= 1.0 + u_tol:
        t_c = min(1.0, max(0.0, t))
        u_c = min(1.0, max(0.0, u))
        pt = (a1[0] + t_c * r[0], a1[1] + t_c * r[1])
        return ("POINT", t_c, u_c, pt)
    return ("NONE", 0.0, 0.0, None)


def _segment_crosses_interior_of_polygon(
    p: Vec2,
    q: Vec2,
    poly: list[Vec2],
    skip_idx_on_poly: int | None,
    eps: float,
) -> bool:
    """Return True if open segment pq crosses any edge of poly."""
    n = len(poly)
    for i in range(n):
        j = (i + 1) % n
        if skip_idx_on_poly is not None and (i == skip_idx_on_poly or j == skip_idx_on_poly):
            continue
        kind, t, u, _ = segment_intersection_2d(p, q, poly[i], poly[j], eps=eps)
        if kind != "NONE":
            return True
    return False


def _is_visible_bridge(
    o_idx: int,
    h_idx: int,
    outer_ccw: list[Vec2],
    hole_ccw: list[Vec2],
    eps: float,
) -> bool:
    """Check whether segment (outer[o_idx], hole[h_idx]) lies strictly inside the annulus."""
    o_pt = outer_ccw[o_idx]
    h_pt = hole_ccw[h_idx]
    if _dist2(o_pt, h_pt) <= eps:
        return False

    # Midpoint must lie strictly inside outer and strictly outside hole
    mid = (0.5 * (o_pt[0] + h_pt[0]), 0.5 * (o_pt[1] + h_pt[1]))
    if point_in_polygon_2d(mid, outer_ccw, eps=eps) != 1:
        return False
    if point_in_polygon_2d(mid, hole_ccw, eps=eps) != -1:
        return False

    # Must not cross any non-incident edge of outer or hole
    if _segment_crosses_interior_of_polygon(o_pt, h_pt, outer_ccw, o_idx, eps=eps):
        return False
    if _segment_crosses_interior_of_polygon(o_pt, h_pt, hole_ccw, h_idx, eps=eps):
        return False

    # Also ensure it doesn't graze through incident edges at t in (0, 1)
    n_o = len(outer_ccw)
    for idx in ((o_idx - 1) % n_o, o_idx):
        a, b = outer_ccw[idx], outer_ccw[(idx + 1) % n_o]
        kind, t, _, _ = segment_intersection_2d(o_pt, h_pt, a, b, eps=eps)
        if kind == "OVERLAP" or (kind == "POINT" and 1e-4 < t < 1.0 - 1e-4):
            return False

    n_h = len(hole_ccw)
    for idx in ((h_idx - 1) % n_h, h_idx):
        a, b = hole_ccw[idx], hole_ccw[(idx + 1) % n_h]
        kind, t, _, _ = segment_intersection_2d(o_pt, h_pt, a, b, eps=eps)
        if kind == "OVERLAP" or (kind == "POINT" and 1e-4 < t < 1.0 - 1e-4):
            return False

    return True


def _slice_annulus_along_bridges(
    outer_ccw: list[Vec2],
    hole_ccw: list[Vec2],
    o1: int,
    h1: int,
    o2: int,
    h2: int,
) -> tuple[list[Vec2], list[Vec2]]:
    """Split an annulus between outer_ccw and hole_ccw along two vertex-disjoint bridges."""
    n_o = len(outer_ccw)
    n_h = len(hole_ccw)

    def outer_arc(start: int, end: int) -> list[Vec2]:
        res: list[Vec2] = []
        idx = start
        while True:
            res.append(outer_ccw[idx])
            if idx == end:
                break
            idx = (idx + 1) % n_o
        return res

    def hole_arc_rev(start: int, end: int) -> list[Vec2]:
        # Traverse hole clockwise (reverse of CCW) from start to end
        res: list[Vec2] = []
        idx = start
        while True:
            res.append(hole_ccw[idx])
            if idx == end:
                break
            idx = (idx - 1) % n_h
        return res

    poly_a = outer_arc(o1, o2) + hole_arc_rev(h2, h1)
    poly_b = outer_arc(o2, o1) + hole_arc_rev(h1, h2)
    return (ensure_ccw_2d(poly_a), ensure_ccw_2d(poly_b))


def find_two_bridges_2d(
    outer_pts: list[Vec2],
    hole_pts: list[Vec2],
    eps: float = EPSILON_DIST,
) -> tuple[list[Vec2], list[Vec2], tuple[tuple[int, int], tuple[int, int]]]:
    """Split outer polygon minus inner hole using two vertex-disjoint, non-crossing bridges.

    In Blender BMesh, a single BMFace cannot repeat vertices, so 2 disjoint bridges
    is the minimum bridge count to represent a coplanar hole cleanly.

    Returns (face_a_ccw, face_b_ccw, ((o1, h1), (o2, h2))).
    """
    outer_ccw = ensure_ccw_2d(outer_pts)
    hole_ccw = ensure_ccw_2d(hole_pts)

    area_outer = polygon_signed_area_2d(outer_ccw)
    area_hole = polygon_signed_area_2d(hole_ccw)
    expected_annulus_area = area_outer - area_hole
    if expected_annulus_area <= EPSILON_AREA:
        raise ValueError("Hole area must be strictly smaller than outer polygon area")

    def _search_pairs(o_poly: list[Vec2], h_poly: list[Vec2]):
        candidates: list[tuple[float, int, int]] = []
        for oi, op in enumerate(o_poly):
            for hi, hp in enumerate(h_poly):
                if _is_visible_bridge(oi, hi, o_poly, h_poly, eps=eps):
                    candidates.append((_dist2(op, hp), oi, hi))
        candidates.sort(key=lambda item: item[0])

        for i in range(len(candidates)):
            _, o1, h1 = candidates[i]
            p1, q1 = o_poly[o1], h_poly[h1]
            for j in range(i + 1, len(candidates)):
                _, o2, h2 = candidates[j]
                if o1 == o2 or h1 == h2:
                    continue
                p2, q2 = o_poly[o2], h_poly[h2]
                kind, _, _, _ = segment_intersection_2d(p1, q1, p2, q2, eps=eps)
                if kind != "NONE":
                    continue
                face_a, face_b = _slice_annulus_along_bridges(o_poly, h_poly, o1, h1, o2, h2)
                area_a = polygon_signed_area_2d(face_a)
                area_b = polygon_signed_area_2d(face_b)
                if area_a <= EPSILON_AREA or area_b <= EPSILON_AREA:
                    continue
                if abs((area_a + area_b) - expected_annulus_area) <= 1e-3 * max(1.0, expected_annulus_area):
                    return (face_a, face_b, ((o1, h1), (o2, h2)))
        return None

    res = _search_pairs(outer_ccw, hole_ccw)
    if res is not None:
        return res

    # Fallback for degenerate concave polygons: subdivide outer edges at midpoints once
    subdivided_outer: list[Vec2] = []
    n_o = len(outer_ccw)
    for i in range(n_o):
        a = outer_ccw[i]
        b = outer_ccw[(i + 1) % n_o]
        subdivided_outer.append(a)
        subdivided_outer.append((0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1])))
    res = _search_pairs(subdivided_outer, hole_ccw)
    if res is not None:
        return res

    raise RuntimeError("Could not find two valid non-crossing bridges between outer and hole")


def _raw_miter_offset_2d(poly_ccw: list[Vec2], signed_distance: float, eps: float = EPSILON_DIST) -> list[Vec2] | None:
    """Compute miter-offset vertices for a CCW polygon.

    Convention: signed_distance > 0 shrinks inward; signed_distance < 0 expands outward.
    """
    n = len(poly_ccw)
    if n < 3:
        return None

    result: list[Vec2] = []
    for i in range(n):
        p_prev = poly_ccw[(i - 1) % n]
        p_curr = poly_ccw[i]
        p_next = poly_ccw[(i + 1) % n]

        e1 = (p_curr[0] - p_prev[0], p_curr[1] - p_prev[1])
        e2 = (p_next[0] - p_curr[0], p_next[1] - p_curr[1])
        l1 = math.hypot(e1[0], e1[1])
        l2 = math.hypot(e2[0], e2[1])
        if l1 <= eps or l2 <= eps:
            return None

        d1 = (e1[0] / l1, e1[1] / l1)
        d2 = (e2[0] / l2, e2[1] / l2)

        # For CCW polygon, inward normal is (-dy, dx)
        n1 = (-d1[1], d1[0])
        n2 = (-d2[1], d2[0])

        denom = _cross2(d1, d2)
        if abs(denom) <= 1e-6:
            # Nearly collinear edges
            if d1[0] * d2[0] + d1[1] * d2[1] < 0.0:
                return None
            nx = 0.5 * (n1[0] + n2[0])
            ny = 0.5 * (n1[1] + n2[1])
            nlen = math.hypot(nx, ny)
            if nlen <= 1e-8:
                return None
            result.append((p_curr[0] + signed_distance * nx / nlen, p_curr[1] + signed_distance * ny / nlen))
            continue

        # Intersection of lines (p_curr + signed_distance * n1 + t * d1) and (p_curr + signed_distance * n2 + u * d2)
        a_pt = (p_curr[0] + signed_distance * n1[0], p_curr[1] + signed_distance * n1[1])
        b_pt = (p_curr[0] + signed_distance * n2[0], p_curr[1] + signed_distance * n2[1])
        diff = (b_pt[0] - a_pt[0], b_pt[1] - a_pt[1])
        t = _cross2(diff, d2) / denom
        result.append((a_pt[0] + t * d1[0], a_pt[1] + t * d1[1]))
    return result


def _is_valid_offset_polygon(orig_ccw: list[Vec2], cand: list[Vec2] | None, inward: bool, eps: float) -> bool:
    """Validate that an offset polygon has no edge inversions or self-intersections."""
    if cand is None or len(cand) != len(orig_ccw):
        return False
    area = polygon_signed_area_2d(cand)
    if area <= EPSILON_AREA:
        return False
    orig_area = polygon_signed_area_2d(orig_ccw)
    if inward and area >= orig_area:
        return False

    n = len(cand)
    for i in range(n):
        oa = orig_ccw[i]
        ob = orig_ccw[(i + 1) % n]
        ca = cand[i]
        cb = cand[(i + 1) % n]
        if _dist2(ca, cb) <= eps:
            return False
        # Edge direction must not flip relative to original edge
        if (ob[0] - oa[0]) * (cb[0] - ca[0]) + (ob[1] - oa[1]) * (cb[1] - ca[1]) <= 0.0:
            return False
        if inward and point_in_polygon_2d(ca, orig_ccw, eps=eps) != 1:
            return False

    # Check non-adjacent segments for self-intersection
    for i in range(n):
        a1, a2 = cand[i], cand[(i + 1) % n]
        for j in range(i + 2, n):
            if i == 0 and j == n - 1:
                continue
            b1, b2 = cand[j], cand[(j + 1) % n]
            kind, _, _, _ = segment_intersection_2d(a1, a2, b1, b2, eps=eps)
            if kind != "NONE":
                return False
    return True


def compute_offset_polygon_2d(
    poly_pts: list[Vec2],
    signed_distance: float,
    eps: float = EPSILON_DIST,
) -> tuple[list[Vec2], float, bool]:
    """Compute a safe miter-offset polygon with automatic clamping against inversion.

    signed_distance > 0 shrinks inward; signed_distance < 0 expands outward.
    Returns (offset_pts_ccw, actual_distance_used, was_clamped).
    """
    orig_ccw = ensure_ccw_2d(poly_pts)
    if abs(signed_distance) <= eps:
        return (list(orig_ccw), 0.0, False)

    inward = signed_distance > 0.0
    cand = _raw_miter_offset_2d(orig_ccw, signed_distance, eps=eps)
    if _is_valid_offset_polygon(orig_ccw, cand, inward=inward, eps=eps):
        assert cand is not None
        return (cand, float(signed_distance), False)

    # Binary search for maximum safe offset magnitude before edge inversion
    lo = 0.0
    hi = abs(signed_distance)
    best_pts = list(orig_ccw)
    best_mag = 0.0
    sign = 1.0 if inward else -1.0

    for _ in range(28):
        mid = 0.5 * (lo + hi)
        trial = _raw_miter_offset_2d(orig_ccw, sign * mid, eps=eps)
        if _is_valid_offset_polygon(orig_ccw, trial, inward=inward, eps=eps):
            assert trial is not None
            lo = mid
            best_pts = trial
            best_mag = mid
        else:
            hi = mid

    # Nudge slightly inside safe region to stay away from degenerate 0-length edge
    safe_mag = max(0.0, best_mag * 0.995)
    if safe_mag > eps:
        final_trial = _raw_miter_offset_2d(orig_ccw, sign * safe_mag, eps=eps)
        if _is_valid_offset_polygon(orig_ccw, final_trial, inward=inward, eps=eps):
            assert final_trial is not None
            return (final_trial, sign * safe_mag, True)

    return (best_pts, sign * best_mag, True)
