# SPDX-License-Identifier: GPL-3.0-or-later
"""Post-operation BMesh sanitization and manifold verification (Manifold Guard)."""

from __future__ import annotations

from collections import deque

from ..constants import EPSILON_AREA, EPSILON_DIST


def _face_connected_shells(bm) -> list[list]:
    """Partition valid BMFaces into edge-connected shells."""
    bm.faces.ensure_lookup_table()
    visited: set = set()
    shells: list[list] = []

    for seed in bm.faces:
        if not seed.is_valid or seed in visited:
            continue
        shell: list = []
        queue = deque([seed])
        visited.add(seed)
        while queue:
            face = queue.popleft()
            shell.append(face)
            for edge in face.edges:
                if not edge.is_valid:
                    continue
                for other in edge.link_faces:
                    if other.is_valid and other not in visited:
                        visited.add(other)
                        queue.append(other)
        shells.append(shell)
    return shells


def _is_closed_shell(shell_faces: list) -> bool:
    """Return True if every edge in shell_faces is shared by exactly 2 faces in the shell."""
    if not shell_faces:
        return False
    shell_set = set(shell_faces)
    for face in shell_faces:
        if not face.is_valid:
            return False
        for edge in face.edges:
            if not edge.is_valid:
                return False
            in_shell = sum(1 for lf in edge.link_faces if lf.is_valid and lf in shell_set)
            if in_shell != 2 or len(edge.link_faces) != 2:
                return False
    return True


def _shell_signed_volume(shell_faces: list) -> float:
    """Compute signed volume of a closed face shell via fan triangulation from origin."""
    vol6 = 0.0
    for face in shell_faces:
        if not face.is_valid or len(face.verts) < 3:
            continue
        v0 = face.verts[0].co
        for i in range(1, len(face.verts) - 1):
            v1 = face.verts[i].co
            v2 = face.verts[i + 1].co
            vol6 += v0.dot(v1.cross(v2))
    return vol6 / 6.0


def _point_inside_closed_bvh(point, bvh) -> bool:
    """Determine if point is strictly inside a closed mesh BVH via ray-cast parity."""
    from mathutils import Vector

    origin = Vector(point)
    # Cast two non-aligned rays and use majority/odd parity to guard against edge grazes
    dirs = (
        Vector((1.0, 0.37139, 0.19283)).normalized(),
        Vector((-0.29183, 1.0, 0.41729)).normalized(),
        Vector((0.18372, -0.41928, 1.0)).normalized(),
    )
    inside_votes = 0
    for direction in dirs:
        hits = 0
        curr = origin + direction * 1e-4
        for _ in range(64):
            loc, _norm, _idx, _dist = bvh.ray_cast(curr, direction)
            if loc is None:
                break
            hits += 1
            curr = loc + direction * 1e-4
        if (hits % 2) == 1:
            inside_votes += 1
    return inside_votes >= 2


def remove_internal_faces(bm, remove_floating_interior: bool = True) -> int:
    """Remove duplicate faces, internal partition faces, and floating interior faces.

    Returns the total number of removed faces.
    """
    import bmesh
    from mathutils.bvhtree import BVHTree

    removed = 0

    # 1. Remove exact duplicate faces sharing the same vertex set
    bm.faces.ensure_lookup_table()
    by_verts: dict[frozenset, list] = {}
    for face in bm.faces:
        if face.is_valid:
            by_verts.setdefault(frozenset(face.verts), []).append(face)

    for _key, group in by_verts.items():
        if len(group) <= 1:
            continue
        # If surrounding edges carry >= 4 link_faces (double partition), remove all; else keep one
        all_heavy = all(len(e.link_faces) >= 4 for e in group[0].edges if e.is_valid)
        to_del = group if all_heavy else group[1:]
        for f in to_del:
            if f.is_valid:
                bm.faces.remove(f)
                removed += 1

    # 2. Iteratively remove internal partition faces whose edges all have >= 3 link_faces
    changed = True
    while changed:
        changed = False
        bm.faces.ensure_lookup_table()
        for face in list(bm.faces):
            if not face.is_valid:
                continue
            edges = [e for e in face.edges if e.is_valid]
            if not edges:
                continue
            if all(len(e.link_faces) >= 3 for e in edges):
                # Ensure removing this face will not leave any edge as boundary (link_faces == 1)
                if all(len(e.link_faces) - 1 >= 2 for e in edges):
                    bm.faces.remove(face)
                    removed += 1
                    changed = True

    # 3. Remove open-shell faces floating strictly inside a closed solid shell
    if remove_floating_interior:
        shells = _face_connected_shells(bm)
        closed_shells = [s for s in shells if _is_closed_shell(s)]
        open_shells = [s for s in shells if not _is_closed_shell(s)]
        if closed_shells and open_shells:
            # Build BVHTree per closed shell cleanly via temporary BMesh
            closed_bvhs = []
            for shell in closed_shells:
                temp_bm = bmesh.new()
                vert_map = {}
                for f in shell:
                    new_vs = []
                    for v in f.verts:
                        tv = vert_map.get(v)
                        if tv is None:
                            tv = temp_bm.verts.new(v.co)
                            vert_map[v] = tv
                        new_vs.append(tv)
                    try:
                        temp_bm.faces.new(new_vs)
                    except ValueError:
                        pass
                temp_bm.normal_update()
                if len(temp_bm.faces) > 0:
                    closed_bvhs.append(BVHTree.FromBMesh(temp_bm))
                temp_bm.free()

            for o_shell in open_shells:
                for face in list(o_shell):
                    if not face.is_valid:
                        continue
                    center = face.calc_center_median()
                    if any(_point_inside_closed_bvh(center, bvh) for bvh in closed_bvhs):
                        bm.faces.remove(face)
                        removed += 1

    return removed


def ensure_outward_normals_per_shell(bm) -> int:
    """Recalculate consistent outward normals for each closed shell; returns flipped shell count."""
    import bmesh

    flipped_shells = 0
    for shell in _face_connected_shells(bm):
        if not _is_closed_shell(shell):
            continue
        bmesh.ops.recalc_face_normals(bm, faces=shell)
        bm.normal_update()
        if _shell_signed_volume(shell) < -EPSILON_AREA:
            for face in shell:
                if face.is_valid:
                    face.normal_flip()
            flipped_shells += 1
    return flipped_shells


def check_manifold_status(bm) -> dict[str, int | float | bool]:
    """Inspect a BMesh and report manifold, boundary, internal, loose, and volume metrics."""
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    non_manifold_edges = 0
    boundary_edges = 0
    loose_edges = 0
    short_edges = 0

    for edge in bm.edges:
        if not edge.is_valid:
            continue
        link_count = len(edge.link_faces)
        if link_count == 0:
            loose_edges += 1
        elif link_count == 1:
            boundary_edges += 1
        elif link_count > 2:
            non_manifold_edges += 1
        if edge.calc_length() <= EPSILON_DIST:
            short_edges += 1

    loose_verts = sum(1 for v in bm.verts if v.is_valid and len(v.link_edges) == 0)
    degenerate_faces = sum(
        1 for f in bm.faces if f.is_valid and f.calc_area() <= EPSILON_AREA
    )
    internal_faces = sum(
        1
        for f in bm.faces
        if f.is_valid and len(f.edges) > 0 and all(len(e.link_faces) >= 3 for e in f.edges)
    )

    inverted_shells = 0
    signed_volume = 0.0
    for shell in _face_connected_shells(bm):
        if _is_closed_shell(shell):
            vol = _shell_signed_volume(shell)
            signed_volume += vol
            if vol < -EPSILON_AREA:
                inverted_shells += 1

    is_manifold = non_manifold_edges == 0
    is_watertight = (
        len(bm.faces) > 0
        and non_manifold_edges == 0
        and boundary_edges == 0
        and loose_edges == 0
        and loose_verts == 0
        and degenerate_faces == 0
        and internal_faces == 0
        and inverted_shells == 0
    )
    return {
        "verts": len(bm.verts),
        "edges": len(bm.edges),
        "faces": len(bm.faces),
        "non_manifold_edges": non_manifold_edges,
        "boundary_edges": boundary_edges,
        "loose_edges": loose_edges,
        "loose_verts": loose_verts,
        "short_edges": short_edges,
        "degenerate_faces": degenerate_faces,
        "internal_faces": internal_faces,
        "inverted_shells": inverted_shells,
        "signed_volume": signed_volume,
        "is_manifold": is_manifold,
        "is_watertight": is_watertight,
    }


def sanitize_bmesh(
    bm,
    preserve_open_wires: bool = False,
    recalc_normals_if_closed: bool = True,
) -> dict[str, int | float | bool]:
    """Deterministic cleanup after 2D/3D BMesh operations (RF-07.1 / RNF-02)."""
    import bmesh

    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    if len(bm.verts) > 0:
        bmesh.ops.remove_doubles(bm, verts=list(bm.verts), dist=EPSILON_DIST)

    # Remove degenerate faces
    bm.faces.ensure_lookup_table()
    degen_faces = [f for f in bm.faces if f.is_valid and f.calc_area() <= EPSILON_AREA]
    if degen_faces:
        bmesh.ops.delete(bm, geom=degen_faces, context="FACES")

    # Remove duplicate / internal partition / floating interior faces
    remove_internal_faces(bm, remove_floating_interior=not preserve_open_wires)

    if not preserve_open_wires:
        bm.edges.ensure_lookup_table()
        loose_edges = [e for e in bm.edges if e.is_valid and len(e.link_faces) == 0]
        if loose_edges:
            bmesh.ops.delete(bm, geom=loose_edges, context="EDGES")

        bm.verts.ensure_lookup_table()
        loose_verts = [v for v in bm.verts if v.is_valid and len(v.link_edges) == 0]
        if loose_verts:
            bmesh.ops.delete(bm, geom=loose_verts, context="VERTS")

    # Second pass on degenerate faces after cleanup
    bm.faces.ensure_lookup_table()
    degen_faces2 = [f for f in bm.faces if f.is_valid and f.calc_area() <= EPSILON_AREA]
    if degen_faces2:
        bmesh.ops.delete(bm, geom=degen_faces2, context="FACES")

    if recalc_normals_if_closed and len(bm.faces) > 0:
        ensure_outward_normals_per_shell(bm)

    bm.normal_update()
    return check_manifold_status(bm)
