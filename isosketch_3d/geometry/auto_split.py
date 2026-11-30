# SPDX-License-Identifier: GPL-3.0-or-later
"""Coplanar BMesh Auto-Split kernel with planar half-edge extraction and bridge edges."""

from __future__ import annotations

import math
from dataclasses import dataclass, field

from ..constants import EPSILON_AREA, EPSILON_DIST
from .manifold_guard import sanitize_bmesh
from .plane import (
    LocalPlane,
    Vec2,
    Vec3,
    ensure_ccw_2d,
    find_two_bridges_2d,
    point_in_polygon_2d,
    point_on_segment_2d,
    polygon_signed_area_2d,
    segment_intersection_2d,
)


@dataclass
class AutoSplitResult:
    """Result metadata from a coplanar auto-split operation."""

    created_faces: list = field(default_factory=list)
    inner_faces: list = field(default_factory=list)
    outer_faces: list = field(default_factory=list)
    created_edges: list = field(default_factory=list)
    bridge_edges: list = field(default_factory=list)
    split_count: int = 0


def _dist2(a: Vec2, b: Vec2) -> float:
    return math.hypot(a[0] - b[0], a[1] - b[1])


def _dist3(a: Vec3, b: Vec3) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def _find_coplanar_faces(bm, plane: LocalPlane, eps_dist: float = EPSILON_DIST * 10.0) -> list:
    """Return all valid BMFaces coplanar with plane."""
    from mathutils import Vector

    p_norm = Vector(plane.normal).normalized()
    coplanar = []
    bm.faces.ensure_lookup_table()
    for face in bm.faces:
        if not face.is_valid:
            continue
        if abs(face.normal.dot(p_norm)) < 1.0 - 1e-3:
            continue
        if all(plane.is_coplanar((v.co.x, v.co.y, v.co.z), eps=eps_dist) for v in face.verts):
            coplanar.append(face)
    return coplanar


def _face_poly_2d(face, plane: LocalPlane) -> list[Vec2]:
    return [plane.to_2d((v.co.x, v.co.y, v.co.z)) for v in face.verts]


def _segments_overlap_face(
    segs_2d: list[tuple[Vec2, Vec2]],
    face_poly_2d: list[Vec2],
    eps: float = EPSILON_DIST,
) -> bool:
    """Return True if any segment intersects, touches, or lies inside face_poly_2d."""
    n = len(face_poly_2d)
    for a, b in segs_2d:
        mid = (0.5 * (a[0] + b[0]), 0.5 * (a[1] + b[1]))
        if point_in_polygon_2d(a, face_poly_2d, eps=eps) >= 0:
            return True
        if point_in_polygon_2d(b, face_poly_2d, eps=eps) >= 0:
            return True
        if point_in_polygon_2d(mid, face_poly_2d, eps=eps) >= 0:
            return True
        for i in range(n):
            kind, _, _, _ = segment_intersection_2d(
                a, b, face_poly_2d[i], face_poly_2d[(i + 1) % n], eps=eps
            )
            if kind != "NONE":
                return True
    return False


def _loop_strictly_inside_face(loop_2d: list[Vec2], face_poly_2d: list[Vec2], eps: float = EPSILON_DIST) -> bool:
    """Return True if all vertices and edges of loop_2d lie strictly inside face_poly_2d."""
    for pt in loop_2d:
        if point_in_polygon_2d(pt, face_poly_2d, eps=eps) != 1:
            return False
    n_l = len(loop_2d)
    n_f = len(face_poly_2d)
    for i in range(n_l):
        a, b = loop_2d[i], loop_2d[(i + 1) % n_l]
        for j in range(n_f):
            kind, _, _, _ = segment_intersection_2d(
                a, b, face_poly_2d[j], face_poly_2d[(j + 1) % n_f], eps=eps
            )
            if kind != "NONE":
                return False
    return True


def _get_or_create_vert(bm, pos_3d: Vec3, vert_pool: list, eps: float = EPSILON_DIST):
    """Find an existing BMVert in vert_pool within eps or create a new one."""
    for v in vert_pool:
        if v.is_valid and _dist3((v.co.x, v.co.y, v.co.z), pos_3d) <= eps:
            return v
    v = bm.verts.new(pos_3d)
    vert_pool.append(v)
    return v


def _split_edge_at_2d_points(
    bm,
    edge,
    split_pts_2d: list[Vec2],
    plane: LocalPlane,
    eps: float = EPSILON_DIST,
) -> list:
    """Split an existing BMEdge in-place at all interior 2D points using bmesh.utils.edge_split."""
    import bmesh

    if not edge.is_valid:
        return []

    v_start = edge.verts[0]
    v_end = edge.verts[1]
    p0 = plane.to_2d((v_start.co.x, v_start.co.y, v_start.co.z))
    p1 = plane.to_2d((v_end.co.x, v_end.co.y, v_end.co.z))
    dx, dy = p1[0] - p0[0], p1[1] - p0[1]
    len_sq = dx * dx + dy * dy
    if len_sq <= eps * eps:
        return [edge]

    edge_len = math.sqrt(len_sq)
    t_tol = eps / edge_len

    # Deduplicate and sort interior parameters t in (0, 1)
    ts: list[float] = []
    for sp in split_pts_2d:
        t = ((sp[0] - p0[0]) * dx + (sp[1] - p0[1]) * dy) / len_sq
        if t_tol < t < 1.0 - t_tol:
            if not any(abs(t - prev) <= t_tol for prev in ts):
                ts.append(t)
    ts.sort()

    if not ts:
        return [edge]

    # Split sequentially from v_start toward v_end.
    # bmesh.utils.edge_split(e, v, fac) creates a new vertex at lerp(v, other, fac)
    # and returns (new_edge, new_vert) where new_edge is adjacent to v? Wait:
    # Let's check exact edge_split behavior by tracking vertex positions rather than assuming order!
    resulting_edges = [edge]
    for target_t in ts:
        target_2d = (p0[0] + dx * target_t, p0[1] + dy * target_t)
        # Find the sub-edge currently containing target_2d
        for sub_e in list(resulting_edges):
            if not sub_e.is_valid:
                continue
            sv0, sv1 = sub_e.verts[0], sub_e.verts[1]
            sp0 = plane.to_2d((sv0.co.x, sv0.co.y, sv0.co.z))
            sp1 = plane.to_2d((sv1.co.x, sv1.co.y, sv1.co.z))
            sdx, sdy = sp1[0] - sp0[0], sp1[1] - sp0[1]
            slen_sq = sdx * sdx + sdy * sdy
            if slen_sq <= eps * eps:
                continue
            local_t = ((target_2d[0] - sp0[0]) * sdx + (target_2d[1] - sp0[1]) * sdy) / slen_sq
            local_tol = eps / math.sqrt(slen_sq)
            if local_tol < local_t < 1.0 - local_tol:
                new_e, new_v = bmesh.utils.edge_split(sub_e, sv0, local_t)
                # Ensure exact plane coordinate on new_v
                p3 = plane.to_3d(target_2d[0], target_2d[1])
                new_v.co = p3
                if new_e is not None and new_e not in resulting_edges:
                    resulting_edges.append(new_e)
                break

    return [e for e in resulting_edges if e.is_valid]


def _make_face_oriented(bm, verts: list, target_normal) -> object | None:
    """Create a BMFace from unique verts and orient its normal along target_normal."""
    from mathutils import Vector

    if len(verts) < 3 or len(set(verts)) != len(verts):
        return None
    try:
        face = bm.faces.new(verts)
    except ValueError:
        return None
    face.normal_update()
    if face.normal.dot(Vector(target_normal)) < 0.0:
        face.normal_flip()
    return face


def _extract_planar_faces_2d(
    nodes: list[Vec2],
    undirected_edges: list[tuple[int, int]],
    eps: float = EPSILON_DIST,
) -> list[list[int]]:
    """Extract minimal simple bounded CCW faces from a 2D planar graph via DCEL traversal.

    Also resolves any holes (inner CW boundary inside an outer face, or repeated pinch
    vertices) using 2-bridge splitting so every returned face is simple and vertex-unique.
    """
    # Prune degree <= 1 nodes iteratively (open wires don't bound faces)
    adj: dict[int, set[int]] = {}
    for u, v in undirected_edges:
        if u == v:
            continue
        adj.setdefault(u, set()).add(v)
        adj.setdefault(v, set()).add(u)

    changed = True
    while changed:
        changed = False
        for u in list(adj.keys()):
            if len(adj[u]) <= 1:
                for v in list(adj[u]):
                    adj[v].discard(u)
                del adj[u]
                changed = True

    if not adj:
        return []

    # Build sorted outgoing half-edges at each node by angle atan2(dy, dx) in (-pi, pi]
    sorted_nbrs: dict[int, list[int]] = {}
    for u, nbrs in adj.items():
        ux, uy = nodes[u]
        sorted_nbrs[u] = sorted(
            nbrs,
            key=lambda v: math.atan2(nodes[v][1] - uy, nodes[v][0] - ux),
        )

    def next_half_edge(u: int, v: int) -> tuple[int, int]:
        # Arriving at v from u: reverse direction is v -> u.
        # To keep face on the LEFT of u -> v, pick the edge just BEFORE (v -> u) in CCW order
        # around v (i.e. largest CCW turn / tightest left turn).
        nbrs = sorted_nbrs[v]
        idx = nbrs.index(u)
        w = nbrs[(idx - 1) % len(nbrs)]
        return (v, w)

    visited: set[tuple[int, int]] = set()
    raw_cycles: list[list[int]] = []

    for u, nbrs in sorted_nbrs.items():
        for v in nbrs:
            he = (u, v)
            if he in visited:
                continue
            cycle: list[int] = []
            curr = he
            safety = 0
            max_steps = len(undirected_edges) * 4 + 16
            while curr not in visited and safety < max_steps:
                visited.add(curr)
                cycle.append(curr[0])
                curr = next_half_edge(curr[0], curr[1])
                safety += 1
            if curr == he and len(cycle) >= 3:
                raw_cycles.append(cycle)

    # Split any cycle that visits a vertex more than once (pinch vertex / filament)
    # into minimal simple sub-cycles
    simple_pos_faces: list[list[int]] = []
    hole_boundaries: list[list[int]] = []

    def decompose_cycle(cyc: list[int]) -> None:
        # Remove back-and-forth spurs (A -> B -> A)
        cleaned = list(cyc)
        removed_spur = True
        while removed_spur and len(cleaned) >= 3:
            removed_spur = False
            m = len(cleaned)
            for i in range(m):
                if cleaned[(i - 1) % m] == cleaned[(i + 1) % m]:
                    # Remove i and (i+1)%m
                    drop = sorted({i, (i + 1) % m}, reverse=True)
                    for d in drop:
                        cleaned.pop(d)
                    removed_spur = True
                    break
        if len(cleaned) < 3:
            return

        # Find earliest repeated vertex
        seen: dict[int, int] = {}
        for idx, vid in enumerate(cleaned):
            if vid in seen:
                start = seen[vid]
                sub = cleaned[start:idx]
                rest = cleaned[:start] + cleaned[idx:]
                decompose_cycle(sub)
                decompose_cycle(rest)
                return
            seen[vid] = idx

        pts = [nodes[i] for i in cleaned]
        area = polygon_signed_area_2d(pts)
        if abs(area) <= EPSILON_AREA:
            return
        if area > 0.0:
            simple_pos_faces.append(cleaned)
        else:
            hole_boundaries.append(cleaned)

    for cyc in raw_cycles:
        decompose_cycle(cyc)

    if not simple_pos_faces:
        return []

    # Separate true outer unbounded boundaries (negative area enclosing all faces of a component)
    # from interior hole boundaries (negative area contained strictly inside a positive face).
    # For each hole boundary, find the smallest-area positive face enclosing it.
    faces_with_holes: dict[int, list[list[int]]] = {i: [] for i in range(len(simple_pos_faces))}
    face_areas = [polygon_signed_area_2d([nodes[k] for k in f]) for f in simple_pos_faces]

    for h_cyc in hole_boundaries:
        h_pts = [nodes[k] for k in h_cyc]
        # Representative interior/boundary test point of the hole
        test_pt = h_pts[0]
        # Pick smallest positive face strictly containing test_pt (or whose area > abs(hole_area) and contains midpoint of a hole edge)
        h_mid = (0.5 * (h_pts[0][0] + h_pts[1][0]), 0.5 * (h_pts[0][1] + h_pts[1][1]))
        h_area = abs(polygon_signed_area_2d(h_pts))
        best_idx = None
        best_area = float("inf")
        for f_idx, f_cyc in enumerate(simple_pos_faces):
            if face_areas[f_idx] <= h_area + EPSILON_AREA:
                continue
            f_pts = [nodes[k] for k in f_cyc]
            # Check h_mid inside f_pts (strictly inside, or boundary if touching at vertex)
            if point_in_polygon_2d(h_mid, f_pts, eps=eps) == 1 or (
                point_in_polygon_2d(test_pt, f_pts, eps=eps) >= 0
                and point_in_polygon_2d(h_mid, f_pts, eps=eps) >= 0
                and set(h_cyc).isdisjoint(set(f_cyc))
            ):
                if face_areas[f_idx] < best_area:
                    best_area = face_areas[f_idx]
                    best_idx = f_idx
        if best_idx is not None:
            faces_with_holes[best_idx].append(list(reversed(h_cyc)))  # CCW hole

    # Resolve any positive face that encloses holes via iterative 2-bridge splitting
    final_faces: list[list[int]] = []
    for f_idx, f_cyc in enumerate(simple_pos_faces):
        holes = faces_with_holes[f_idx]
        if not holes:
            final_faces.append(f_cyc)
            continue

        # Iteratively split f_cyc with each hole using find_two_bridges_2d
        current_polys: list[list[int]] = [f_cyc]
        for h_cyc in holes:
            h_pts = [nodes[k] for k in h_cyc]
            h_mid = (0.5 * (h_pts[0][0] + h_pts[1][0]), 0.5 * (h_pts[0][1] + h_pts[1][1]))
            next_polys: list[list[int]] = []
            handled = False
            for p_cyc in current_polys:
                p_pts = [nodes[k] for k in p_cyc]
                if not handled and point_in_polygon_2d(h_mid, p_pts, eps=eps) == 1:
                    fa_pts, fb_pts, _ = find_two_bridges_2d(p_pts, h_pts, eps=eps)
                    # Map 2D points back to node indices (adding new node if midpoint fallback was used)
                    def pts_to_indices(poly_pts: list[Vec2]) -> list[int]:
                        res: list[int] = []
                        for pt in poly_pts:
                            found = None
                            for nid in p_cyc + h_cyc:
                                if _dist2(nodes[nid], pt) <= eps:
                                    found = nid
                                    break
                            if found is None:
                                nodes.append(pt)
                                found = len(nodes) - 1
                            res.append(found)
                        return res

                    next_polys.append(pts_to_indices(fa_pts))
                    next_polys.append(pts_to_indices(fb_pts))
                    handled = True
                else:
                    next_polys.append(p_cyc)
            current_polys = next_polys
        final_faces.extend(current_polys)

    return final_faces


def _auto_split_arrangement(
    bm,
    new_segs_2d: list[tuple[Vec2, Vec2]],
    affected_faces: list,
    plane: LocalPlane,
    closed_loop_2d: list[Vec2] | None = None,
    preserve_open_wires: bool = False,
    eps: float = EPSILON_DIST,
) -> AutoSplitResult:
    """Split affected coplanar faces and integrate new 2D segments via planar arrangement."""
    result = AutoSplitResult()
    target_normal = tuple(affected_faces[0].normal)

    # Step 1: Collect unique existing edges on affected_faces
    old_edges: list = []
    seen_e = set()
    for f in affected_faces:
        for e in f.edges:
            if e not in seen_e:
                seen_e.add(e)
                old_edges.append(e)

    # Step 2: Find intersections between new_segs_2d and old_edges -> split old_edges in-place
    edge_split_pts: dict[object, list[Vec2]] = {}
    new_seg_params: list[list[float]] = [[0.0, 1.0] for _ in new_segs_2d]

    for e in old_edges:
        ea = plane.to_2d((e.verts[0].co.x, e.verts[0].co.y, e.verts[0].co.z))
        eb = plane.to_2d((e.verts[1].co.x, e.verts[1].co.y, e.verts[1].co.z))
        elen = _dist2(ea, eb)
        if elen <= eps:
            continue
        for si, (sa, sb) in enumerate(new_segs_2d):
            slen = _dist2(sa, sb)
            if slen <= eps:
                continue
            kind, t_new, t_old, pt = segment_intersection_2d(sa, sb, ea, eb, eps=eps)
            if kind == "POINT" and pt is not None:
                edge_split_pts.setdefault(e, []).append(pt)
                new_seg_params[si].append(t_new)
            elif kind == "OVERLAP":
                # Project endpoints of each onto the other
                for end_pt in (sa, sb):
                    if point_on_segment_2d(end_pt, ea, eb, eps=eps):
                        edge_split_pts.setdefault(e, []).append(end_pt)
                for end_pt in (ea, eb):
                    if point_on_segment_2d(end_pt, sa, sb, eps=eps):
                        t_e = ((end_pt[0] - sa[0]) * (sb[0] - sa[0]) + (end_pt[1] - sa[1]) * (sb[1] - sa[1])) / (slen * slen)
                        new_seg_params[si].append(min(1.0, max(0.0, t_e)))

    # Also check intersections among new_segs_2d themselves
    for i in range(len(new_segs_2d)):
        sa1, sa2 = new_segs_2d[i]
        for j in range(i + 1, len(new_segs_2d)):
            sb1, sb2 = new_segs_2d[j]
            kind, ti, tj, _ = segment_intersection_2d(sa1, sa2, sb1, sb2, eps=eps)
            if kind == "POINT":
                new_seg_params[i].append(ti)
                new_seg_params[j].append(tj)

    for e, pts in edge_split_pts.items():
        _split_edge_at_2d_points(bm, e, pts, plane, eps=eps)

    # Step 3: Build unified 2D node table from all vertices currently on affected_faces
    nodes: list[Vec2] = []
    node_verts: list = []

    def register_vert(v) -> int:
        p2 = plane.to_2d((v.co.x, v.co.y, v.co.z))
        for idx, existing_p2 in enumerate(nodes):
            if _dist2(existing_p2, p2) <= eps:
                return idx
        nodes.append(p2)
        node_verts.append(v)
        return len(nodes) - 1

    def register_point_2d(p2: Vec2) -> int:
        for idx, existing_p2 in enumerate(nodes):
            if _dist2(existing_p2, p2) <= eps:
                return idx
        nodes.append(p2)
        node_verts.append(None)
        return len(nodes) - 1

    raw_undirected: set[tuple[int, int]] = set()
    for f in affected_faces:
        if not f.is_valid:
            continue
        for e in f.edges:
            if not e.is_valid:
                continue
            u = register_vert(e.verts[0])
            v = register_vert(e.verts[1])
            if u != v:
                raw_undirected.add((min(u, v), max(u, v)))

    # Add subdivided new segments
    for si, (sa, sb) in enumerate(new_segs_2d):
        slen = _dist2(sa, sb)
        if slen <= eps:
            continue
        ts = sorted(new_seg_params[si])
        dedup_ts: list[float] = []
        t_tol = eps / slen
        for t in ts:
            t_c = min(1.0, max(0.0, t))
            if not dedup_ts or abs(t_c - dedup_ts[-1]) > t_tol:
                dedup_ts.append(t_c)
        if len(dedup_ts) < 2:
            dedup_ts = [0.0, 1.0]
        for k in range(len(dedup_ts) - 1):
            t0, t1 = dedup_ts[k], dedup_ts[k + 1]
            p_a = (sa[0] + (sb[0] - sa[0]) * t0, sa[1] + (sb[1] - sa[1]) * t0)
            p_b = (sa[0] + (sb[0] - sa[0]) * t1, sa[1] + (sb[1] - sa[1]) * t1)
            u = register_point_2d(p_a)
            v = register_point_2d(p_b)
            if u != v:
                raw_undirected.add((min(u, v), max(u, v)))

    # Ensure any node lying strictly inside an undirected edge splits that edge before cycle tracing
    final_edges: set[tuple[int, int]] = set()
    for u, v in raw_undirected:
        pa, pb = nodes[u], nodes[v]
        dx, dy = pb[0] - pa[0], pb[1] - pa[1]
        len_sq = dx * dx + dy * dy
        if len_sq <= eps * eps:
            continue
        on_edge: list[tuple[float, int]] = [(0.0, u), (1.0, v)]
        for nid, pn in enumerate(nodes):
            if nid == u or nid == v:
                continue
            if point_on_segment_2d(pn, pa, pb, eps=eps):
                t = ((pn[0] - pa[0]) * dx + (pn[1] - pa[1]) * dy) / len_sq
                if 1e-4 < t < 1.0 - 1e-4:
                    on_edge.append((t, nid))
        on_edge.sort(key=lambda item: item[0])
        for k in range(len(on_edge) - 1):
            nu, nv = on_edge[k][1], on_edge[k + 1][1]
            if nu != nv:
                final_edges.add((min(nu, nv), max(nu, nv)))

    face_node_cycles = _extract_planar_faces_2d(nodes, list(final_edges), eps=eps)
    if not face_node_cycles:
        return result

    # Materialize BMVerts for all referenced nodes
    for nid in range(len(nodes)):
        if node_verts[nid] is None:
            node_verts[nid] = bm.verts.new(plane.to_3d(nodes[nid][0], nodes[nid][1]))

    # Remove old affected BMFaces ONLY (keep edges/verts intact so adjacent 3D walls remain manifold)
    for f in affected_faces:
        if f.is_valid:
            bm.faces.remove(f)

    # Create new faces
    loop_ccw = ensure_ccw_2d(closed_loop_2d) if closed_loop_2d else None
    for cyc in face_node_cycles:
        verts = [node_verts[nid] for nid in cyc]
        new_f = _make_face_oriented(bm, verts, target_normal)
        if new_f is None:
            continue
        result.created_faces.append(new_f)
        if loop_ccw is not None:
            c2d = plane.to_2d(tuple(new_f.calc_center_median()))
            if point_in_polygon_2d(c2d, loop_ccw, eps=eps) == 1:
                result.inner_faces.append(new_f)
            else:
                result.outer_faces.append(new_f)
        else:
            result.outer_faces.append(new_f)

    if preserve_open_wires:
        # Create any remaining open wire edges from new_segs_2d not bound by faces
        for u, v in final_edges:
            va, vb = node_verts[u], node_verts[v]
            if va is not None and vb is not None and va.is_valid and vb.is_valid and va != vb:
                if bm.edges.get((va, vb)) is None:
                    e = bm.edges.new((va, vb))
                    result.created_edges.append(e)

    result.split_count = len(result.created_faces)
    return result


def auto_split_closed_loop(
    bm,
    loop_points_3d: list[Vec3],
    plane: LocalPlane,
    sanitize: bool = True,
) -> AutoSplitResult:
    """Insert a closed 2D loop onto a BMesh, auto-splitting coplanar faces cleanly (RF-05)."""
    if len(loop_points_3d) < 3:
        raise ValueError("Closed loop requires at least 3 distinct points")

    # Project points strictly to plane & deduplicate consecutive near-identical points
    loop_2d_raw: list[Vec2] = []
    for p3 in loop_points_3d:
        p2 = plane.to_2d(p3)
        if not loop_2d_raw or _dist2(loop_2d_raw[-1], p2) > EPSILON_DIST:
            loop_2d_raw.append(p2)
    if len(loop_2d_raw) >= 2 and _dist2(loop_2d_raw[0], loop_2d_raw[-1]) <= EPSILON_DIST:
        loop_2d_raw.pop()
    if len(loop_2d_raw) < 3:
        raise ValueError("Degenerate closed loop after deduplication")

    loop_2d = ensure_ccw_2d(loop_2d_raw)
    if polygon_signed_area_2d(loop_2d) <= EPSILON_AREA:
        raise ValueError("Closed loop has zero area")

    segs_2d = [(loop_2d[i], loop_2d[(i + 1) % len(loop_2d)]) for i in range(len(loop_2d))]
    coplanar_faces = _find_coplanar_faces(bm, plane)
    affected = [f for f in coplanar_faces if _segments_overlap_face(segs_2d, _face_poly_2d(f, plane))]

    result = AutoSplitResult()

    if not affected:
        # Case 1: Standalone new 2D face (no overlap with existing coplanar faces)
        vert_pool = [v for v in bm.verts if v.is_valid and plane.is_coplanar((v.co.x, v.co.y, v.co.z))]
        verts = [_get_or_create_vert(bm, plane.to_3d(u, v), vert_pool) for (u, v) in loop_2d]
        face = _make_face_oriented(bm, verts, plane.normal)
        if face is not None:
            result.created_faces.append(face)
            result.inner_faces.append(face)
            result.created_edges.extend(list(face.edges))
            result.split_count = 1
        if sanitize:
            sanitize_bmesh(bm, preserve_open_wires=False)
        return result

    if len(affected) == 1:
        target_face = affected[0]
        outer_2d = _face_poly_2d(target_face, plane)
        if _loop_strictly_inside_face(loop_2d, outer_2d):
            # Case 2: Loop strictly inside a single coplanar face -> 2 disjoint bridge edges
            target_normal = tuple(target_face.normal)
            face_a_2d, face_b_2d, _ = find_two_bridges_2d(outer_2d, loop_2d, eps=EPSILON_DIST)

            # Map existing outer verts by 2D position; if midpoint fallback was used, split outer edge
            outer_verts = list(target_face.verts)
            vert_pool = list(outer_verts)

            # Check if any vertex in face_a_2d / face_b_2d lies on an outer edge midpoint not in vert_pool or loop_2d
            def resolve_pt_to_vert(pt2: Vec2):
                for ov in vert_pool:
                    if ov.is_valid and _dist2(plane.to_2d((ov.co.x, ov.co.y, ov.co.z)), pt2) <= EPSILON_DIST:
                        return ov
                # Check if pt2 lies on an existing outer edge
                for oe in list(target_face.edges):
                    if not oe.is_valid:
                        continue
                    ea = plane.to_2d((oe.verts[0].co.x, oe.verts[0].co.y, oe.verts[0].co.z))
                    eb = plane.to_2d((oe.verts[1].co.x, oe.verts[1].co.y, oe.verts[1].co.z))
                    if point_on_segment_2d(pt2, ea, eb, eps=EPSILON_DIST):
                        _split_edge_at_2d_points(bm, oe, [pt2], plane, eps=EPSILON_DIST)
                        for fv in target_face.verts:
                            if _dist2(plane.to_2d((fv.co.x, fv.co.y, fv.co.z)), pt2) <= EPSILON_DIST:
                                vert_pool.append(fv)
                                return fv
                nv = bm.verts.new(plane.to_3d(pt2[0], pt2[1]))
                vert_pool.append(nv)
                return nv

            inner_verts = [resolve_pt_to_vert(pt) for pt in loop_2d]
            a_verts = [resolve_pt_to_vert(pt) for pt in face_a_2d]
            b_verts = [resolve_pt_to_vert(pt) for pt in face_b_2d]

            outer_vert_set = set(target_face.verts)
            inner_vert_set = set(inner_verts)

            # Delete ONLY target_face (preserving perimeter edges/verts for watertight 3D solids)
            bm.faces.remove(target_face)

            inner_face = _make_face_oriented(bm, inner_verts, target_normal)
            outer_a = _make_face_oriented(bm, a_verts, target_normal)
            outer_b = _make_face_oriented(bm, b_verts, target_normal)

            for f_new, is_inner in ((inner_face, True), (outer_a, False), (outer_b, False)):
                if f_new is not None:
                    result.created_faces.append(f_new)
                    if is_inner:
                        result.inner_faces.append(f_new)
                    else:
                        result.outer_faces.append(f_new)

            for f_new in result.created_faces:
                for e in f_new.edges:
                    v0, v1 = e.verts[0], e.verts[1]
                    if (v0 in outer_vert_set and v1 in inner_vert_set) or (
                        v1 in outer_vert_set and v0 in inner_vert_set
                    ):
                        if e not in result.bridge_edges:
                            result.bridge_edges.append(e)

            result.split_count = len(result.created_faces)
            if sanitize:
                sanitize_bmesh(bm, preserve_open_wires=False)
            return result

    # Case 3: Crossing or touching edges of one or more coplanar faces
    result = _auto_split_arrangement(
        bm,
        new_segs_2d=segs_2d,
        affected_faces=affected,
        plane=plane,
        closed_loop_2d=loop_2d,
        preserve_open_wires=False,
    )
    if sanitize:
        sanitize_bmesh(bm, preserve_open_wires=False)
    return result


def auto_split_polyline(
    bm,
    points_3d: list[Vec3],
    plane: LocalPlane,
    close_if_loop: bool = True,
    sanitize: bool = True,
) -> AutoSplitResult:
    """Insert an open or closed polyline onto BMesh, splitting coplanar faces when a chord/loop closes."""
    if len(points_3d) < 2:
        raise ValueError("Polyline requires at least 2 points")

    pts_2d: list[Vec2] = []
    for p3 in points_3d:
        p2 = plane.to_2d(p3)
        if not pts_2d or _dist2(pts_2d[-1], p2) > EPSILON_DIST:
            pts_2d.append(p2)
    if len(pts_2d) < 2:
        raise ValueError("Degenerate polyline")

    if close_if_loop and len(points_3d) >= 3 and _dist2(plane.to_2d(points_3d[0]), plane.to_2d(points_3d[-1])) <= EPSILON_DIST:
        return auto_split_closed_loop(bm, points_3d[:-1], plane, sanitize=sanitize)

    segs_2d = [(pts_2d[i], pts_2d[i + 1]) for i in range(len(pts_2d) - 1)]
    coplanar_faces = _find_coplanar_faces(bm, plane)
    affected = [f for f in coplanar_faces if _segments_overlap_face(segs_2d, _face_poly_2d(f, plane))]

    if affected:
        result = _auto_split_arrangement(
            bm,
            new_segs_2d=segs_2d,
            affected_faces=affected,
            plane=plane,
            closed_loop_2d=None,
            preserve_open_wires=True,
        )
        if sanitize:
            sanitize_bmesh(bm, preserve_open_wires=True)
        return result

    # No affected coplanar faces -> create open wire edges cleanly
    result = AutoSplitResult()
    vert_pool = [v for v in bm.verts if v.is_valid and plane.is_coplanar((v.co.x, v.co.y, v.co.z))]
    verts = [_get_or_create_vert(bm, plane.to_3d(u, v), vert_pool) for (u, v) in pts_2d]
    for i in range(len(verts) - 1):
        va, vb = verts[i], verts[i + 1]
        if va != vb:
            edge = bm.edges.get((va, vb)) or bm.edges.new((va, vb))
            result.created_edges.append(edge)
    if sanitize:
        sanitize_bmesh(bm, preserve_open_wires=True)
    return result
