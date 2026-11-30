# SPDX-License-Identifier: GPL-3.0-or-later
"""Post-operation BMesh sanitization and manifold verification (Manifold Guard)."""

from __future__ import annotations

from ..constants import EPSILON_AREA, EPSILON_DIST


def check_manifold_status(bm) -> dict[str, int | bool]:
    """Inspect a BMesh and report manifold, boundary, loose, and degenerate counts."""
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

    is_manifold = non_manifold_edges == 0
    is_watertight = (
        len(bm.faces) > 0
        and non_manifold_edges == 0
        and boundary_edges == 0
        and loose_edges == 0
        and loose_verts == 0
        and degenerate_faces == 0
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
        "is_manifold": is_manifold,
        "is_watertight": is_watertight,
    }


def sanitize_bmesh(
    bm,
    preserve_open_wires: bool = False,
    recalc_normals_if_closed: bool = True,
) -> dict[str, int | bool]:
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

    # Collapse/remove ultra-short edges only if they have no valid length
    bm.edges.ensure_lookup_table()
    if not preserve_open_wires:
        loose_edges = [e for e in bm.edges if e.is_valid and len(e.link_faces) == 0]
        if loose_edges:
            bmesh.ops.delete(bm, geom=loose_edges, context="EDGES")

        bm.verts.ensure_lookup_table()
        loose_verts = [v for v in bm.verts if v.is_valid and len(v.link_edges) == 0]
        if loose_verts:
            bmesh.ops.delete(bm, geom=loose_verts, context="VERTS")

    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()
    if recalc_normals_if_closed and len(bm.faces) > 0:
        is_closed = all(
            e.is_valid and e.is_manifold and not e.is_boundary
            for e in bm.edges
        )
        if is_closed:
            bmesh.ops.recalc_face_normals(bm, faces=list(bm.faces))

    bm.normal_update()
    return check_manifold_status(bm)
