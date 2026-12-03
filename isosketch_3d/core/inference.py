# SPDX-License-Identifier: GPL-3.0-or-later
"""Real-time BVHTree Inference Engine, priority snapping, axis locks, and hover projections (RF-03)."""

from __future__ import annotations

import json
import math
import time
from dataclasses import dataclass, field
from enum import Enum

from ..constants import (
    CIRCLES_PROP_KEY,
    COLOR_AXIS_INFERENCE,
    COLOR_AXIS_X,
    COLOR_AXIS_Y,
    COLOR_AXIS_Z,
    COLOR_SNAP_CIRCLE_CENTER,
    COLOR_SNAP_ENDPOINT,
    COLOR_SNAP_GRID,
    COLOR_SNAP_INTERSECTION,
    COLOR_SNAP_MIDPOINT,
    COLOR_SNAP_ON_EDGE,
    COLOR_SNAP_ON_FACE,
    COLOR_SNAP_ON_GUIDE,
    EPSILON_DIST,
    HOVER_DELAY_SEC,
    MAX_BVH_CANDIDATE_FACES,
    SNAP_RADIUS_CIRCLE_CENTER_PX,
    SNAP_RADIUS_EDGE_PX,
    SNAP_RADIUS_ENDPOINT_PX,
    SNAP_RADIUS_GUIDE_PX,
    SNAP_RADIUS_INTERSECTION_PX,
    SNAP_RADIUS_MIDPOINT_PX,
)
from ..geometry.plane import LocalPlane, Vec3


class SnapType(str, Enum):
    ENDPOINT = "ENDPOINT"
    INTERSECTION = "INTERSECTION"
    CIRCLE_CENTER = "CIRCLE_CENTER"
    MIDPOINT = "MIDPOINT"
    ON_EDGE = "ON_EDGE"
    ON_GUIDE = "ON_GUIDE"
    ON_FACE = "ON_FACE"
    GRID = "GRID"
    BASE_PLANE = "BASE_PLANE"


class AxisLockMode(str, Enum):
    NONE = "NONE"
    X = "X"
    Y = "Y"
    Z = "Z"
    PARALLEL = "PARALLEL"
    PERPENDICULAR = "PERPENDICULAR"


SNAP_COLORS: dict[SnapType, tuple[float, float, float, float]] = {
    SnapType.ENDPOINT: COLOR_SNAP_ENDPOINT,
    SnapType.INTERSECTION: COLOR_SNAP_INTERSECTION,
    SnapType.CIRCLE_CENTER: COLOR_SNAP_CIRCLE_CENTER,
    SnapType.MIDPOINT: COLOR_SNAP_MIDPOINT,
    SnapType.ON_EDGE: COLOR_SNAP_ON_EDGE,
    SnapType.ON_GUIDE: COLOR_SNAP_ON_GUIDE,
    SnapType.ON_FACE: COLOR_SNAP_ON_FACE,
    SnapType.GRID: COLOR_SNAP_GRID,
    SnapType.BASE_PLANE: COLOR_SNAP_GRID,
}

SNAP_LABELS: dict[SnapType, str] = {
    SnapType.ENDPOINT: "Endpoint",
    SnapType.INTERSECTION: "Intersection",
    SnapType.CIRCLE_CENTER: "Circle Center",
    SnapType.MIDPOINT: "Midpoint",
    SnapType.ON_EDGE: "On Edge",
    SnapType.ON_GUIDE: "On Guide",
    SnapType.ON_FACE: "On Face",
    SnapType.GRID: "Grid",
    SnapType.BASE_PLANE: "Base Plane",
}


@dataclass
class SnapResult:
    """Output of an Inference Engine query."""

    point: Vec3
    snap_type: SnapType
    color: tuple[float, float, float, float]
    label: str
    normal: Vec3 = (0.0, 0.0, 1.0)
    plane: LocalPlane = field(default_factory=lambda: LocalPlane.world_xy(0.0))
    hit_object: object | None = None
    hit_face_index: int = -1
    hit_edge_dir: Vec3 | None = None
    axis_lock: AxisLockMode = AxisLockMode.NONE
    shift_locked: bool = False
    axis_line: tuple[Vec3, Vec3, tuple[float, float, float, float]] | None = None
    guide_lines: list[tuple[Vec3, Vec3, tuple[float, float, float, float]]] = field(default_factory=list)


@dataclass
class _CachedObjectBVH:
    bvh: object
    topo_sig: tuple
    world_mat: object
    world_mat_inv: object
    normal_mat: object
    circles: list[tuple[Vec3, Vec3]]


class SceneBVHCache:
    """Per-object BVHTree cache invalidated only when topology or transform changes (RNF-01)."""

    def __init__(self) -> None:
        self._entries: dict[str, _CachedObjectBVH] = {}

    def invalidate(self, obj_name: str | None = None) -> None:
        if obj_name is None:
            self._entries.clear()
        else:
            self._entries.pop(obj_name, None)

    @staticmethod
    def _parse_circles(obj) -> list[tuple[Vec3, Vec3]]:
        raw = obj.get(CIRCLES_PROP_KEY)
        if not raw:
            return []
        try:
            items = json.loads(raw) if isinstance(raw, str) else list(raw)
        except Exception:
            return []
        out: list[tuple[Vec3, Vec3]] = []
        for item in items:
            c = item.get("center")
            n = item.get("normal", (0.0, 0.0, 1.0))
            if c and len(c) == 3:
                out.append(((float(c[0]), float(c[1]), float(c[2])), (float(n[0]), float(n[1]), float(n[2]))))
        return out

    def get_entry(self, obj, depsgraph=None) -> _CachedObjectBVH | None:
        """Build or return cached BVHTree entry for a Mesh object."""
        import bmesh
        from mathutils.bvhtree import BVHTree

        if obj is None or obj.type != "MESH":
            return None
        mesh = obj.data
        if mesh is None:
            return None

        world_mat = obj.matrix_world.copy()
        mat_sig = tuple(round(v, 7) for row in world_mat for v in row)

        if obj.mode == "EDIT":
            bm = bmesh.from_edit_mesh(mesh)
            sig = ("EDIT", len(bm.verts), len(bm.edges), len(bm.faces), mat_sig)
            cached = self._entries.get(obj.name)
            if cached is not None and cached.topo_sig == sig:
                return cached
            bvh = BVHTree.FromBMesh(bm)
        else:
            sig = ("OBJECT", len(mesh.vertices), len(mesh.edges), len(mesh.polygons), mat_sig)
            cached = self._entries.get(obj.name)
            if cached is not None and cached.topo_sig == sig:
                return cached
            if depsgraph is not None and len(mesh.polygons) > 0:
                bvh = BVHTree.FromObject(obj, depsgraph)
            else:
                bm = bmesh.new()
                bm.from_mesh(mesh)
                bvh = BVHTree.FromBMesh(bm)
                bm.free()

        world_mat_inv = world_mat.inverted_safe()
        normal_mat = world_mat_inv.to_3x3().transposed()
        entry = _CachedObjectBVH(
            bvh=bvh,
            topo_sig=sig,
            world_mat=world_mat,
            world_mat_inv=world_mat_inv,
            normal_mat=normal_mat,
            circles=self._parse_circles(obj),
        )
        self._entries[obj.name] = entry
        return entry


def _dist3(a: Vec3, b: Vec3) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def _closest_point_on_segment_3d(p: Vec3, a: Vec3, b: Vec3) -> tuple[Vec3, float]:
    """Return (closest_point, t in [0, 1]) on 3D segment ab."""
    abx, aby, abz = b[0] - a[0], b[1] - a[1], b[2] - a[2]
    len_sq = abx * abx + aby * aby + abz * abz
    if len_sq <= 1e-12:
        return (a, 0.0)
    t = ((p[0] - a[0]) * abx + (p[1] - a[1]) * aby + (p[2] - a[2]) * abz) / len_sq
    t = min(1.0, max(0.0, t))
    return ((a[0] + abx * t, a[1] + aby * t, a[2] + abz * t), t)


def _closest_points_between_lines_3d(
    p1: Vec3,
    d1: Vec3,
    p2: Vec3,
    d2: Vec3,
) -> tuple[Vec3, Vec3, float] | None:
    """Compute closest points on two 3D lines L1(s) and L2(t) and distance between them."""
    r = (p1[0] - p2[0], p1[1] - p2[1], p1[2] - p2[2])
    a = d1[0] * d1[0] + d1[1] * d1[1] + d1[2] * d1[2]
    e = d2[0] * d2[0] + d2[1] * d2[1] + d2[2] * d2[2]
    f = d2[0] * r[0] + d2[1] * r[1] + d2[2] * r[2]
    if a <= 1e-12 or e <= 1e-12:
        return None
    b = d1[0] * d2[0] + d1[1] * d2[1] + d1[2] * d2[2]
    c = d1[0] * r[0] + d1[1] * r[1] + d1[2] * r[2]
    denom = a * e - b * b
    if abs(denom) <= 1e-9:
        return None
    s = (b * f - c * e) / denom
    t = (a * f - b * c) / denom
    q1 = (p1[0] + d1[0] * s, p1[1] + d1[1] * s, p1[2] + d1[2] * s)
    q2 = (p2[0] + d2[0] * t, p2[1] + d2[1] * t, p2[2] + d2[2] * t)
    return (q1, q2, _dist3(q1, q2))


def _closest_point_between_ray_and_line_3d(
    ray_origin: Vec3,
    ray_dir: Vec3,
    line_origin: Vec3,
    line_dir: Vec3,
) -> Vec3:
    """Project mouse ray onto a locked 3D axis line."""
    res = _closest_points_between_lines_3d(line_origin, line_dir, ray_origin, ray_dir)
    if res is None:
        return line_origin
    return res[0]


def _closest_point_on_ray_to_segment_3d(
    ray_origin: Vec3,
    ray_dir: Vec3,
    seg_a: Vec3,
    seg_b: Vec3,
) -> Vec3:
    """Return closest point on segment ab to 3D ray."""
    d = (seg_b[0] - seg_a[0], seg_b[1] - seg_a[1], seg_b[2] - seg_a[2])
    seg_len = math.sqrt(d[0] * d[0] + d[1] * d[1] + d[2] * d[2])
    if seg_len <= 1e-9:
        return seg_a
    u = (d[0] / seg_len, d[1] / seg_len, d[2] / seg_len)
    res = _closest_points_between_lines_3d(seg_a, u, ray_origin, ray_dir)
    if res is None:
        return seg_a
    pt_on_line = res[0]
    clamped, _ = _closest_point_on_segment_3d(pt_on_line, seg_a, seg_b)
    return clamped


def _normalize3(v: Vec3) -> Vec3:
    l = math.sqrt(v[0] * v[0] + v[1] * v[1] + v[2] * v[2])
    if l <= 1e-12:
        return (1.0, 0.0, 0.0)
    return (v[0] / l, v[1] / l, v[2] / l)


def _dot3(a: Vec3, b: Vec3) -> float:
    return a[0] * b[0] + a[1] * b[1] + a[2] * b[2]


def _cross3(a: Vec3, b: Vec3) -> Vec3:
    return (
        a[1] * b[2] - a[2] * b[1],
        a[2] * b[0] - a[0] * b[2],
        a[0] * b[1] - a[1] * b[0],
    )


class InferenceEngine:
    """Real-time SketchUp-style snap and inference resolver."""

    def __init__(self, bvh_cache: SceneBVHCache | None = None) -> None:
        self.bvh_cache = bvh_cache or SceneBVHCache()
        self.axis_lock: AxisLockMode = AxisLockMode.NONE
        self.locked_dir: Vec3 | None = None
        self.shift_locked: bool = False
        self.shift_locked_dir: Vec3 | None = None
        self.shift_locked_plane: LocalPlane | None = None
        self.shift_locked_origin: Vec3 | None = None

        # Hover inference state
        self._hover_target_key: tuple | None = None
        self._hover_target_point: Vec3 | None = None
        self._hover_target_dir: Vec3 | None = None
        self._hover_start_time: float = 0.0
        self.pinned_hover_point: Vec3 | None = None
        self.pinned_hover_dir: Vec3 | None = None

    def clear_locks(self) -> None:
        self.axis_lock = AxisLockMode.NONE
        self.locked_dir = None
        self.shift_locked = False
        self.shift_locked_dir = None
        self.shift_locked_plane = None
        self.shift_locked_origin = None

    def clear_hover(self) -> None:
        self._hover_target_key = None
        self._hover_target_point = None
        self._hover_target_dir = None
        self._hover_start_time = 0.0
        self.pinned_hover_point = None
        self.pinned_hover_dir = None

    def update_axis_lock_key(
        self,
        key_type: str,
        ref_edge_dir: Vec3 | None = None,
        ref_face_normal: Vec3 | None = None,
    ) -> AxisLockMode:
        """Toggle arrow-key axis locks (RF-03): Right=X, Left=Y, Up=Z, Down=Parallel/Perp."""
        mapping = {
            "RIGHT_ARROW": (AxisLockMode.X, (1.0, 0.0, 0.0)),
            "LEFT_ARROW": (AxisLockMode.Y, (0.0, 1.0, 0.0)),
            "UP_ARROW": (AxisLockMode.Z, (0.0, 0.0, 1.0)),
        }
        if key_type in mapping:
            target_mode, target_dir = mapping[key_type]
            if self.axis_lock == target_mode:
                self.axis_lock = AxisLockMode.NONE
                self.locked_dir = None
            else:
                self.axis_lock = target_mode
                self.locked_dir = target_dir
            return self.axis_lock

        if key_type == "DOWN_ARROW":
            if self.axis_lock == AxisLockMode.PARALLEL:
                # Cycle PARALLEL -> PERPENDICULAR -> NONE
                if ref_edge_dir is not None and ref_face_normal is not None:
                    perp = _cross3(ref_face_normal, ref_edge_dir)
                    if math.sqrt(_dot3(perp, perp)) > 1e-6:
                        self.axis_lock = AxisLockMode.PERPENDICULAR
                        self.locked_dir = _normalize3(perp)
                        return self.axis_lock
                self.axis_lock = AxisLockMode.NONE
                self.locked_dir = None
                return self.axis_lock
            if self.axis_lock == AxisLockMode.PERPENDICULAR:
                self.axis_lock = AxisLockMode.NONE
                self.locked_dir = None
                return self.axis_lock

            # Activate PARALLEL (or PERPENDICULAR fallback to face normal)
            if ref_edge_dir is not None:
                self.axis_lock = AxisLockMode.PARALLEL
                self.locked_dir = _normalize3(ref_edge_dir)
            elif ref_face_normal is not None:
                self.axis_lock = AxisLockMode.PERPENDICULAR
                self.locked_dir = _normalize3(ref_face_normal)
            return self.axis_lock

        return self.axis_lock

    def set_shift_lock(self, held: bool, current_result: SnapResult | None = None, anchor_point: Vec3 | None = None) -> None:
        """Hold Shift to lock current active axis/inference/plane contextually (RF-03)."""
        if not held:
            self.shift_locked = False
            self.shift_locked_dir = None
            self.shift_locked_plane = None
            self.shift_locked_origin = None
            return

        if self.shift_locked:
            return

        self.shift_locked = True
        if self.axis_lock != AxisLockMode.NONE and self.locked_dir is not None:
            self.shift_locked_dir = self.locked_dir
            self.shift_locked_origin = anchor_point or (current_result.point if current_result else (0.0, 0.0, 0.0))
            return

        if current_result is not None:
            if anchor_point is not None:
                delta = (
                    current_result.point[0] - anchor_point[0],
                    current_result.point[1] - anchor_point[1],
                    current_result.point[2] - anchor_point[2],
                )
                dlen = math.sqrt(_dot3(delta, delta))
                if dlen > EPSILON_DIST:
                    u = (delta[0] / dlen, delta[1] / dlen, delta[2] / dlen)
                    # Snap to X/Y/Z if already aligned
                    for ax in ((1.0, 0.0, 0.0), (0.0, 1.0, 0.0), (0.0, 0.0, 1.0)):
                        if abs(_dot3(u, ax)) > 0.995:
                            self.shift_locked_dir = ax
                            self.shift_locked_origin = anchor_point
                            return
                    if current_result.hit_edge_dir is not None:
                        self.shift_locked_dir = _normalize3(current_result.hit_edge_dir)
                        self.shift_locked_origin = anchor_point
                        return
            self.shift_locked_plane = current_result.plane
            self.shift_locked_origin = current_result.point

    def _collect_local_geometry(
        self,
        obj,
        entry: _CachedObjectBVH,
        local_center: Vec3,
        hit_face_idx: int,
        search_radius: float,
    ) -> tuple[dict[int, Vec3], list[tuple[int, int, Vec3, Vec3]]]:
        """Collect candidate vertices and edges ONLY from the local neighborhood of hit_face_idx."""
        mesh = obj.data
        verts_world: dict[int, Vec3] = {}
        edge_pairs: dict[tuple[int, int], tuple[Vec3, Vec3]] = {}
        world_mat = entry.world_mat

        def add_vert(v_idx: int, local_co) -> Vec3:
            if v_idx not in verts_world:
                w = world_mat @ local_co
                verts_world[v_idx] = (float(w.x), float(w.y), float(w.z))
            return verts_world[v_idx]

        # Collect faces from BVH range query (bounded by MAX_BVH_CANDIDATE_FACES)
        face_indices: set[int] = set()
        if hit_face_idx >= 0:
            face_indices.add(hit_face_idx)
        for _loc, _norm, f_idx, _dist in entry.bvh.find_nearest_range(local_center, search_radius):
            face_indices.add(f_idx)
            if len(face_indices) >= MAX_BVH_CANDIDATE_FACES:
                break

        if obj.mode == "EDIT":
            import bmesh

            bm = bmesh.from_edit_mesh(mesh)
            bm.verts.ensure_lookup_table()
            bm.faces.ensure_lookup_table()
            for f_idx in face_indices:
                if 0 <= f_idx < len(bm.faces):
                    f = bm.faces[f_idx]
                    if not f.is_valid:
                        continue
                    for e in f.edges:
                        v0, v1 = e.verts[0], e.verts[1]
                        p0 = add_vert(v0.index, v0.co)
                        p1 = add_vert(v1.index, v1.co)
                        key = (min(v0.index, v1.index), max(v0.index, v1.index))
                        edge_pairs[key] = (p0, p1)
            # Also include small wire-only geometry if mesh has no polygons
            if len(bm.faces) == 0 and len(bm.edges) <= 2000:
                for e in bm.edges:
                    if not e.is_valid:
                        continue
                    v0, v1 = e.verts[0], e.verts[1]
                    p0 = add_vert(v0.index, v0.co)
                    p1 = add_vert(v1.index, v1.co)
                    key = (min(v0.index, v1.index), max(v0.index, v1.index))
                    edge_pairs[key] = (p0, p1)
        else:
            polys = mesh.polygons
            mverts = mesh.vertices
            for f_idx in face_indices:
                if 0 <= f_idx < len(polys):
                    poly = polys[f_idx]
                    v_ids = list(poly.vertices)
                    n_v = len(v_ids)
                    for i in range(n_v):
                        vi0 = v_ids[i]
                        vi1 = v_ids[(i + 1) % n_v]
                        p0 = add_vert(vi0, mverts[vi0].co)
                        p1 = add_vert(vi1, mverts[vi1].co)
                        key = (min(vi0, vi1), max(vi0, vi1))
                        edge_pairs[key] = (p0, p1)
            if len(polys) == 0 and len(mesh.edges) <= 2000:
                for e in mesh.edges:
                    vi0, vi1 = e.vertices[0], e.vertices[1]
                    p0 = add_vert(vi0, mverts[vi0].co)
                    p1 = add_vert(vi1, mverts[vi1].co)
                    key = (min(vi0, vi1), max(vi0, vi1))
                    edge_pairs[key] = (p0, p1)

        edges_out = [(k[0], k[1], pts[0], pts[1]) for k, pts in edge_pairs.items()]
        return (verts_world, edges_out)

    def _update_hover(self, best_key: tuple | None, best_pt: Vec3 | None, best_dir: Vec3 | None, now: float) -> None:
        if best_key is None or best_pt is None:
            self._hover_target_key = None
            return
        if best_key != self._hover_target_key or now < self._hover_start_time:
            self._hover_target_key = best_key
            self._hover_target_point = best_pt
            self._hover_target_dir = best_dir
            self._hover_start_time = now
        elif (now - self._hover_start_time) >= HOVER_DELAY_SEC:
            self.pinned_hover_point = best_pt
            if best_dir is not None:
                self.pinned_hover_dir = best_dir

    def query_ray(
        self,
        scene,
        depsgraph,
        ray_origin: Vec3,
        ray_dir: Vec3,
        project_2d_fn,
        mouse_xy: tuple[float, float],
        anchor_point: Vec3 | None = None,
        working_plane: LocalPlane | None = None,
        snap_scale: float = 1.0,
        now: float | None = None,
    ) -> SnapResult:
        """Resolve exact 3D snap point, inference guides, and axis locks from a mouse ray."""
        from mathutils import Vector

        ts = time.monotonic() if now is None else float(now)
        r_origin_v = Vector(ray_origin)
        r_dir_v = Vector(ray_dir).normalized()

        # 1. Raycast all visible Mesh objects via cached BVHTrees
        best_hit_dist = float("inf")
        best_obj = None
        best_entry: _CachedObjectBVH | None = None
        best_hit_world: Vec3 | None = None
        best_hit_norm: Vec3 = (0.0, 0.0, 1.0)
        best_face_idx = -1
        best_hit_local: Vec3 = (0.0, 0.0, 0.0)

        mesh_objects = [
            o for o in scene.objects
            if o.type == "MESH" and o.visible_get()
        ]
        for obj in mesh_objects:
            entry = self.bvh_cache.get_entry(obj, depsgraph=depsgraph)
            if entry is None:
                continue
            loc_o = entry.world_mat_inv @ r_origin_v
            loc_d = (entry.world_mat_inv.to_3x3() @ r_dir_v).normalized()
            hit_loc, hit_norm, face_idx, _loc_dist = entry.bvh.ray_cast(loc_o, loc_d)
            if hit_loc is not None:
                w_loc = entry.world_mat @ hit_loc
                w_dist = (w_loc - r_origin_v).length
                if w_dist < best_hit_dist:
                    best_hit_dist = w_dist
                    best_obj = obj
                    best_entry = entry
                    best_hit_world = (float(w_loc.x), float(w_loc.y), float(w_loc.z))
                    wn = (entry.normal_mat @ hit_norm).normalized()
                    best_hit_norm = (float(wn.x), float(wn.y), float(wn.z))
                    best_face_idx = int(face_idx)
                    best_hit_local = (float(hit_loc.x), float(hit_loc.y), float(hit_loc.z))

        base_plane = working_plane or LocalPlane.world_xy(0.0)
        plane_pt = base_plane.intersect_ray(ray_origin, (r_dir_v.x, r_dir_v.y, r_dir_v.z))
        if plane_pt is None:
            plane_pt = base_plane.origin

        # Determine search radius in world mm from hit depth (fallback 15.0 mm)
        approx_depth = best_hit_dist if best_hit_world is not None else max(10.0, _dist3(ray_origin, plane_pt))
        world_search_radius = max(4.0, approx_depth * 0.04)

        # If raycast missed faces, check nearest face/wire in neighborhood of plane_pt
        candidate_verts: dict[tuple[str, int], Vec3] = {}
        candidate_edges: list[tuple[str, int, int, Vec3, Vec3]] = []
        candidate_circles: list[tuple[str, Vec3, Vec3]] = []

        if best_obj is not None and best_entry is not None:
            vmap, elist = self._collect_local_geometry(
                best_obj, best_entry, best_hit_local, best_face_idx, world_search_radius
            )
            for vi, pt in vmap.items():
                candidate_verts[(best_obj.name, vi)] = pt
            for v0, v1, p0, p1 in elist:
                candidate_edges.append((best_obj.name, v0, v1, p0, p1))
            for c_pt, c_n in best_entry.circles:
                candidate_circles.append((best_obj.name, c_pt, c_n))
        else:
            # Check small wire-only objects and nearest BVH hit near plane_pt
            for obj in mesh_objects:
                entry = self.bvh_cache.get_entry(obj, depsgraph=depsgraph)
                if entry is None:
                    continue
                loc_probe = entry.world_mat_inv @ Vector(plane_pt)
                if len(obj.data.polygons) > 0:
                    near_loc, _near_norm, near_idx, near_d = entry.bvh.find_nearest(loc_probe, world_search_radius)
                    if near_loc is not None:
                        vmap, elist = self._collect_local_geometry(
                            obj, entry, (near_loc.x, near_loc.y, near_loc.z), int(near_idx), world_search_radius
                        )
                        for vi, pt in vmap.items():
                            candidate_verts[(obj.name, vi)] = pt
                        for v0, v1, p0, p1 in elist:
                            candidate_edges.append((obj.name, v0, v1, p0, p1))
                elif len(obj.data.vertices) <= 2000:
                    vmap, elist = self._collect_local_geometry(
                        obj, entry, (loc_probe.x, loc_probe.y, loc_probe.z), -1, world_search_radius
                    )
                    for vi, pt in vmap.items():
                        candidate_verts[(obj.name, vi)] = pt
                    for v0, v1, p0, p1 in elist:
                        candidate_edges.append((obj.name, v0, v1, p0, p1))
                for c_pt, c_n in entry.circles:
                    candidate_circles.append((obj.name, c_pt, c_n))

        def screen_dist_px(pt3: Vec3) -> float:
            p2 = project_2d_fn(pt3)
            if p2 is None:
                return float("inf")
            return math.hypot(p2[0] - mouse_xy[0], p2[1] - mouse_xy[1])

        # Collect scene guides
        props = getattr(scene, "isosketch", None)
        guides = getattr(props, "guides", []) if props is not None else []
        guide_segments: list[tuple[Vec3, Vec3]] = []
        for g in guides:
            gp1 = (float(g.p1[0]), float(g.p1[1]), float(g.p1[2]))
            gp2 = (float(g.p2[0]), float(g.p2[1]), float(g.p2[2]))
            if getattr(g, "is_infinite", True):
                gd = _normalize3((gp2[0] - gp1[0], gp2[1] - gp1[1], gp2[2] - gp1[2]))
                mid = (0.5 * (gp1[0] + gp2[0]), 0.5 * (gp1[1] + gp2[1]), 0.5 * (gp1[2] + gp2[2]))
                guide_segments.append((
                    (mid[0] - gd[0] * 5000.0, mid[1] - gd[1] * 5000.0, mid[2] - gd[2] * 5000.0),
                    (mid[0] + gd[0] * 5000.0, mid[1] + gd[1] * 5000.0, mid[2] + gd[2] * 5000.0),
                ))
            else:
                guide_segments.append((gp1, gp2))

        # --- Priority 1: ENDPOINT (12 px), tie-broken by depth closest to camera ---
        best_ep_px = SNAP_RADIUS_ENDPOINT_PX * snap_scale
        best_ep_depth = float("inf")
        best_ep: tuple[tuple[str, int], Vec3] | None = None
        for vkey, vpt in candidate_verts.items():
            d_px = screen_dist_px(vpt)
            if d_px <= SNAP_RADIUS_ENDPOINT_PX * snap_scale:
                depth = _dist3(ray_origin, vpt)
                if d_px < best_ep_px - 0.25 or (abs(d_px - best_ep_px) <= 0.25 and depth < best_ep_depth):
                    best_ep_px = d_px
                    best_ep_depth = depth
                    best_ep = (vkey, vpt)

        # --- Priority 2: INTERSECTION (11 px, edge x edge / guide x edge / guide x guide) ---
        best_int_px = SNAP_RADIUS_INTERSECTION_PX * snap_scale
        best_int: Vec3 | None = None
        # An endpoint always wins, so there is no need to test every line pair.
        if best_ep is None:
            # A finite edge whose projected bounds miss the capture area
            # cannot contribute a visible intersection. Keep clipped edges.
            all_local_lines: list[tuple[Vec3, Vec3, bool]] = []
            x, y = mouse_xy
            radius = best_int_px
            for _, _, _, p0, p1 in candidate_edges[:48]:
                a = project_2d_fn(p0)
                b = project_2d_fn(p1)
                if a is not None and b is not None and (
                    max(a[0], b[0]) < x - radius or min(a[0], b[0]) > x + radius
                    or max(a[1], b[1]) < y - radius or min(a[1], b[1]) > y + radius
                ):
                    continue
                all_local_lines.append((p0, p1, True))
            all_local_lines.extend((ga, gb, False) for ga, gb in guide_segments)

            for i in range(len(all_local_lines)):
                a1, a2, is_seg_a = all_local_lines[i]
                da = (a2[0] - a1[0], a2[1] - a1[1], a2[2] - a1[2])
                if _dot3(da, da) <= 1e-12:
                    continue
                for j in range(i + 1, len(all_local_lines)):
                    b1, b2, is_seg_b = all_local_lines[j]
                    # Skip edges sharing an endpoint
                    if is_seg_a and is_seg_b:
                        if (
                            _dist3(a1, b1) <= EPSILON_DIST
                            or _dist3(a1, b2) <= EPSILON_DIST
                            or _dist3(a2, b1) <= EPSILON_DIST
                            or _dist3(a2, b2) <= EPSILON_DIST
                        ):
                            continue
                    db = (b2[0] - b1[0], b2[1] - b1[1], b2[2] - b1[2])
                    if _dot3(db, db) <= 1e-12:
                        continue
                    res = _closest_points_between_lines_3d(a1, _normalize3(da), b1, _normalize3(db))
                    if res is None or res[2] > EPSILON_DIST * 10.0:
                        continue
                    q = (0.5 * (res[0][0] + res[1][0]), 0.5 * (res[0][1] + res[1][1]), 0.5 * (res[0][2] + res[1][2]))
                    # Ensure point lies on finite segment(s)
                    if is_seg_a:
                        ca, _ = _closest_point_on_segment_3d(q, a1, a2)
                        if _dist3(ca, q) > EPSILON_DIST * 10.0:
                            continue
                    if is_seg_b:
                        cb, _ = _closest_point_on_segment_3d(q, b1, b2)
                        if _dist3(cb, q) > EPSILON_DIST * 10.0:
                            continue
                    d_px = screen_dist_px(q)
                    if d_px <= best_int_px:
                        best_int_px = d_px
                        best_int = q

        # --- Priority 3: CIRCLE_CENTER (11 px) ---
        best_cc_px = SNAP_RADIUS_CIRCLE_CENTER_PX * snap_scale
        best_cc: tuple[Vec3, Vec3] | None = None
        for _oname, cpt, cnorm in candidate_circles:
            d_px = screen_dist_px(cpt)
            if d_px <= best_cc_px:
                best_cc_px = d_px
                best_cc = (cpt, cnorm)

        # --- Priority 4: MIDPOINT (10 px) ---
        best_mid_px = SNAP_RADIUS_MIDPOINT_PX * snap_scale
        best_mid: tuple[tuple[str, int, int], Vec3, Vec3] | None = None
        for oname, v0, v1, p0, p1 in candidate_edges:
            mid = (0.5 * (p0[0] + p1[0]), 0.5 * (p0[1] + p1[1]), 0.5 * (p0[2] + p1[2]))
            d_px = screen_dist_px(mid)
            if d_px <= best_mid_px:
                best_mid_px = d_px
                best_mid = ((oname, v0, v1), mid, _normalize3((p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])))

        # --- Priority 5: ON_EDGE (8 px) ---
        best_edge_px = SNAP_RADIUS_EDGE_PX * snap_scale
        best_edge: tuple[tuple[str, int, int], Vec3, Vec3] | None = None
        for oname, v0, v1, p0, p1 in candidate_edges:
            pt_e = _closest_point_on_ray_to_segment_3d(ray_origin, (r_dir_v.x, r_dir_v.y, r_dir_v.z), p0, p1)
            d_px = screen_dist_px(pt_e)
            if d_px <= best_edge_px:
                best_edge_px = d_px
                best_edge = ((oname, v0, v1), pt_e, _normalize3((p1[0] - p0[0], p1[1] - p0[1], p1[2] - p0[2])))

        # --- Priority 5b: ON_GUIDE (8 px) ---
        best_guide_px = SNAP_RADIUS_GUIDE_PX * snap_scale
        best_guide: tuple[Vec3, Vec3] | None = None
        for ga, gb in guide_segments:
            pt_g = _closest_point_on_ray_to_segment_3d(ray_origin, (r_dir_v.x, r_dir_v.y, r_dir_v.z), ga, gb)
            d_px = screen_dist_px(pt_g)
            if d_px <= best_guide_px:
                best_guide_px = d_px
                best_guide = (pt_g, _normalize3((gb[0] - ga[0], gb[1] - ga[1], gb[2] - ga[2])))

        # Select winning candidate strictly according to PRD priority hierarchy
        chosen_plane = (
            LocalPlane.from_origin_and_normal(best_hit_world, best_hit_norm)
            if best_hit_world is not None
            else base_plane
        )

        if best_ep is not None:
            vkey, pt = best_ep
            self._update_hover(("VERT", vkey), pt, None, ts)
            result = SnapResult(
                point=pt,
                snap_type=SnapType.ENDPOINT,
                color=SNAP_COLORS[SnapType.ENDPOINT],
                label=SNAP_LABELS[SnapType.ENDPOINT],
                normal=best_hit_norm if best_hit_world is not None else chosen_plane.normal,
                plane=chosen_plane,
                hit_object=best_obj,
                hit_face_index=best_face_idx,
            )
        elif best_int is not None:
            self._update_hover(("INT", round(best_int[0], 3), round(best_int[1], 3), round(best_int[2], 3)), best_int, None, ts)
            result = SnapResult(
                point=best_int,
                snap_type=SnapType.INTERSECTION,
                color=SNAP_COLORS[SnapType.INTERSECTION],
                label=SNAP_LABELS[SnapType.INTERSECTION],
                normal=best_hit_norm if best_hit_world is not None else chosen_plane.normal,
                plane=chosen_plane,
                hit_object=best_obj,
                hit_face_index=best_face_idx,
            )
        elif best_cc is not None:
            cpt, cnorm = best_cc
            cc_plane = LocalPlane.from_origin_and_normal(cpt, cnorm)
            self._update_hover(("CC", round(cpt[0], 3), round(cpt[1], 3), round(cpt[2], 3)), cpt, None, ts)
            result = SnapResult(
                point=cpt,
                snap_type=SnapType.CIRCLE_CENTER,
                color=SNAP_COLORS[SnapType.CIRCLE_CENTER],
                label=SNAP_LABELS[SnapType.CIRCLE_CENTER],
                normal=cnorm,
                plane=cc_plane,
                hit_object=best_obj,
                hit_face_index=best_face_idx,
            )
        elif best_mid is not None:
            ekey, mpt, edir = best_mid
            self._update_hover(("EDGE_MID", ekey), mpt, edir, ts)
            result = SnapResult(
                point=mpt,
                snap_type=SnapType.MIDPOINT,
                color=SNAP_COLORS[SnapType.MIDPOINT],
                label=SNAP_LABELS[SnapType.MIDPOINT],
                normal=best_hit_norm if best_hit_world is not None else chosen_plane.normal,
                plane=chosen_plane,
                hit_object=best_obj,
                hit_face_index=best_face_idx,
                hit_edge_dir=edir,
            )
        elif best_edge is not None:
            ekey, ept, edir = best_edge
            self._update_hover(("EDGE", ekey), ept, edir, ts)
            result = SnapResult(
                point=ept,
                snap_type=SnapType.ON_EDGE,
                color=SNAP_COLORS[SnapType.ON_EDGE],
                label=SNAP_LABELS[SnapType.ON_EDGE],
                normal=best_hit_norm if best_hit_world is not None else chosen_plane.normal,
                plane=chosen_plane,
                hit_object=best_obj,
                hit_face_index=best_face_idx,
                hit_edge_dir=edir,
            )
        elif best_guide is not None:
            gpt, gdir = best_guide
            result = SnapResult(
                point=gpt,
                snap_type=SnapType.ON_GUIDE,
                color=SNAP_COLORS[SnapType.ON_GUIDE],
                label=SNAP_LABELS[SnapType.ON_GUIDE],
                normal=chosen_plane.normal,
                plane=chosen_plane,
                hit_edge_dir=gdir,
            )
        elif best_hit_world is not None:
            self._update_hover(None, None, None, ts)
            result = SnapResult(
                point=best_hit_world,
                snap_type=SnapType.ON_FACE,
                color=SNAP_COLORS[SnapType.ON_FACE],
                label=SNAP_LABELS[SnapType.ON_FACE],
                normal=best_hit_norm,
                plane=chosen_plane,
                hit_object=best_obj,
                hit_face_index=best_face_idx,
            )
        else:
            self._update_hover(None, None, None, ts)
            grid_enabled = bool(getattr(props, "grid_snap_enabled", False)) if props is not None else False
            grid_step = max(0.01, float(getattr(props, "grid_step_mm", 1.0))) if props is not None else 1.0
            if grid_enabled:
                u, v = base_plane.to_2d(plane_pt)
                su = round(u / grid_step) * grid_step
                sv = round(v / grid_step) * grid_step
                gpt = base_plane.to_3d(su, sv)
                result = SnapResult(
                    point=gpt,
                    snap_type=SnapType.GRID,
                    color=SNAP_COLORS[SnapType.GRID],
                    label=f"{SNAP_LABELS[SnapType.GRID]} ({grid_step:g} mm)",
                    normal=base_plane.normal,
                    plane=base_plane,
                )
            else:
                result = SnapResult(
                    point=plane_pt,
                    snap_type=SnapType.BASE_PLANE,
                    color=SNAP_COLORS[SnapType.BASE_PLANE],
                    label=SNAP_LABELS[SnapType.BASE_PLANE],
                    normal=base_plane.normal,
                    plane=base_plane,
                )

        # --- Apply Explicit Axis Lock or Shift Contextual Lock ---
        active_lock_dir: Vec3 | None = None
        lock_color = COLOR_AXIS_INFERENCE
        lock_label = ""

        if self.axis_lock != AxisLockMode.NONE and self.locked_dir is not None:
            active_lock_dir = self.locked_dir
            if self.axis_lock == AxisLockMode.X:
                lock_color = COLOR_AXIS_X
                lock_label = "X Axis"
            elif self.axis_lock == AxisLockMode.Y:
                lock_color = COLOR_AXIS_Y
                lock_label = "Y Axis"
            elif self.axis_lock == AxisLockMode.Z:
                lock_color = COLOR_AXIS_Z
                lock_label = "Z Axis"
            elif self.axis_lock == AxisLockMode.PARALLEL:
                lock_color = COLOR_AXIS_INFERENCE
                lock_label = "Parallel"
            elif self.axis_lock == AxisLockMode.PERPENDICULAR:
                lock_color = COLOR_AXIS_INFERENCE
                lock_label = "Perpendicular"
        elif self.shift_locked and self.shift_locked_dir is not None:
            active_lock_dir = self.shift_locked_dir
            lock_color = COLOR_AXIS_INFERENCE
            lock_label = "Locked"

        if active_lock_dir is not None:
            line_orig = anchor_point or self.shift_locked_origin or result.point
            # If snapped to explicit geometry (Endpoint/Midpoint/Int/Center/Edge), project that snap point onto the locked axis!
            # Otherwise project mouse ray onto the locked axis line.
            if result.snap_type in (
                SnapType.ENDPOINT,
                SnapType.INTERSECTION,
                SnapType.CIRCLE_CENTER,
                SnapType.MIDPOINT,
                SnapType.ON_EDGE,
                SnapType.ON_GUIDE,
            ):
                diff = (
                    result.point[0] - line_orig[0],
                    result.point[1] - line_orig[1],
                    result.point[2] - line_orig[2],
                )
                proj_t = _dot3(diff, active_lock_dir)
                constrained = (
                    line_orig[0] + active_lock_dir[0] * proj_t,
                    line_orig[1] + active_lock_dir[1] * proj_t,
                    line_orig[2] + active_lock_dir[2] * proj_t,
                )
                result.guide_lines.append((result.point, constrained, lock_color))
                result.point = constrained
            else:
                result.point = _closest_point_between_ray_and_line_3d(
                    ray_origin,
                    (r_dir_v.x, r_dir_v.y, r_dir_v.z),
                    line_orig,
                    active_lock_dir,
                )

            result.axis_lock = self.axis_lock
            result.shift_locked = self.shift_locked
            span = 2000.0
            result.axis_line = (
                (line_orig[0] - active_lock_dir[0] * span, line_orig[1] - active_lock_dir[1] * span, line_orig[2] - active_lock_dir[2] * span),
                (line_orig[0] + active_lock_dir[0] * span, line_orig[1] + active_lock_dir[1] * span, line_orig[2] + active_lock_dir[2] * span),
                lock_color,
            )
            if lock_label:
                result.label = f"{result.label} [{lock_label}]" if result.snap_type != SnapType.BASE_PLANE else lock_label

        elif self.shift_locked and self.shift_locked_plane is not None:
            result.shift_locked = True
            if result.snap_type not in (SnapType.ENDPOINT, SnapType.INTERSECTION, SnapType.MIDPOINT, SnapType.CIRCLE_CENTER):
                pt_on_p = self.shift_locked_plane.intersect_ray(ray_origin, (r_dir_v.x, r_dir_v.y, r_dir_v.z))
                if pt_on_p is not None:
                    result.point = pt_on_p
            else:
                result.point = self.shift_locked_plane.project_point(result.point)
            result.plane = self.shift_locked_plane

        # --- Dynamic Axial & Hover Alignment Projections ---
        if active_lock_dir is None and anchor_point is not None:
            delta = (
                result.point[0] - anchor_point[0],
                result.point[1] - anchor_point[1],
                result.point[2] - anchor_point[2],
            )
            dlen = math.sqrt(_dot3(delta, delta))
            if dlen > 0.5:
                u = (delta[0] / dlen, delta[1] / dlen, delta[2] / dlen)
                for ax, col, lbl in (
                    ((1.0, 0.0, 0.0), COLOR_AXIS_X, "X Axis"),
                    ((0.0, 1.0, 0.0), COLOR_AXIS_Y, "Y Axis"),
                    ((0.0, 0.0, 1.0), COLOR_AXIS_Z, "Z Axis"),
                ):
                    if abs(_dot3(u, ax)) > 0.9985:
                        proj_len = _dot3(delta, ax)
                        snapped = (
                            anchor_point[0] + ax[0] * proj_len,
                            anchor_point[1] + ax[1] * proj_len,
                            anchor_point[2] + ax[2] * proj_len,
                        )
                        result.point = snapped
                        result.guide_lines.append((anchor_point, snapped, col))
                        if result.snap_type in (SnapType.BASE_PLANE, SnapType.GRID, SnapType.ON_FACE):
                            result.label = lbl
                            result.color = col
                        break

        if self.pinned_hover_point is not None:
            hp = self.pinned_hover_point
            if _dist3(hp, result.point) > 0.5:
                for ax, col, lbl in (
                    ((1.0, 0.0, 0.0), COLOR_AXIS_X, "From Point (X)"),
                    ((0.0, 1.0, 0.0), COLOR_AXIS_Y, "From Point (Y)"),
                    ((0.0, 0.0, 1.0), COLOR_AXIS_Z, "From Point (Z)"),
                ):
                    dvec = (result.point[0] - hp[0], result.point[1] - hp[1], result.point[2] - hp[2])
                    dlen = math.sqrt(_dot3(dvec, dvec))
                    if dlen > 0.5 and abs(_dot3(dvec, ax) / dlen) > 0.9985:
                        proj_t = _dot3(dvec, ax)
                        aligned = (hp[0] + ax[0] * proj_t, hp[1] + ax[1] * proj_t, hp[2] + ax[2] * proj_t)
                        result.point = aligned
                        result.guide_lines.append((hp, aligned, col))
                        result.label = lbl
                        break

        return result

    def query(
        self,
        context,
        mouse_xy: tuple[float, float],
        anchor_point: Vec3 | None = None,
        working_plane: LocalPlane | None = None,
        now: float | None = None,
    ) -> SnapResult:
        """Query InferenceEngine from a live Blender 3D Viewport context."""
        from bpy_extras.view3d_utils import (
            location_3d_to_region_2d,
            region_2d_to_origin_3d,
            region_2d_to_vector_3d,
        )
        from mathutils import Vector

        region = getattr(context, "region", None)
        rv3d = getattr(context, "region_data", None)
        if region is None or rv3d is None:
            plane = working_plane or LocalPlane.world_xy(0.0)
            return SnapResult(
                point=plane.origin,
                snap_type=SnapType.BASE_PLANE,
                color=SNAP_COLORS[SnapType.BASE_PLANE],
                label=SNAP_LABELS[SnapType.BASE_PLANE],
                plane=plane,
            )

        ray_origin = region_2d_to_origin_3d(region, rv3d, mouse_xy)
        ray_dir = region_2d_to_vector_3d(region, rv3d, mouse_xy)
        depsgraph = context.evaluated_depsgraph_get()
        prefs = None
        try:
            prefs = context.preferences.addons[__package__.split(".")[0]].preferences
        except Exception:
            prefs = None
        snap_scale = float(getattr(prefs, "snap_radius_scale", 1.0)) if prefs is not None else 1.0

        def project_2d(pt3: Vec3):
            p2 = location_3d_to_region_2d(region, rv3d, Vector(pt3))
            if p2 is None:
                return None
            return (float(p2.x), float(p2.y))

        return self.query_ray(
            scene=context.scene,
            depsgraph=depsgraph,
            ray_origin=(float(ray_origin.x), float(ray_origin.y), float(ray_origin.z)),
            ray_dir=(float(ray_dir.x), float(ray_dir.y), float(ray_dir.z)),
            project_2d_fn=project_2d,
            mouse_xy=mouse_xy,
            anchor_point=anchor_point,
            working_plane=working_plane,
            snap_scale=snap_scale,
            now=now,
        )
