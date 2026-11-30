# SPDX-License-Identifier: GPL-3.0-or-later
"""3D print mesh diagnostics: non-manifold, inverted normals, thin walls, and overhangs (RF-07.2)."""

from __future__ import annotations

from dataclasses import dataclass, field
import math

from ..constants import (
    DEFAULT_MIN_WALL_MM,
    DEFAULT_OVERHANG_ANGLE_DEG,
    EPSILON_ANGLE,
    EPSILON_AREA,
)


def scale_to_millimeters(scale_length: float) -> float:
    """Return multiplier converting Blender scene units into millimeters."""
    return 1000.0 * float(scale_length)


def compute_overhang_angle_deg(normal_z: float) -> float:
    """Return overhang angle in degrees measured from vertical (0 deg = wall, 90 deg = horizontal ceiling)."""
    if normal_z >= 0.0:
        return 0.0
    clamped = max(0.0, min(1.0, -float(normal_z)))
    return math.degrees(math.asin(clamped))


def is_overhang_face(
    normal_z: float,
    vert_zs_mm: list[float],
    threshold_deg: float = DEFAULT_OVERHANG_ANGLE_DEG,
    build_plate_tol_mm: float = 1e-2,
) -> bool:
    """Return True when a downward face exceeds threshold_deg and does not sit on the Z=0 build plate."""
    if normal_z >= -EPSILON_ANGLE:
        return False
    if vert_zs_mm and max(abs(float(z)) for z in vert_zs_mm) <= build_plate_tol_mm:
        return False
    return compute_overhang_angle_deg(normal_z) > (float(threshold_deg) + 1e-3)


@dataclass
class DiagnosticsReport:
    """Summary counts and world-space overlay buffers from 3D print diagnostics."""

    object_name: str
    non_manifold_edges: int = 0
    boundary_edges: int = 0
    non_manifold_verts: int = 0
    inverted_faces: int = 0
    thin_wall_faces: int = 0
    overhang_faces: int = 0
    is_watertight: bool = False
    min_wall_mm: float = DEFAULT_MIN_WALL_MM
    overhang_angle_deg: float = DEFAULT_OVERHANG_ANGLE_DEG
    non_manifold_edge_coords: list[tuple[float, float, float]] = field(default_factory=list)
    inverted_tris: list[tuple[float, float, float]] = field(default_factory=list)
    thin_wall_tris: list[tuple[float, float, float]] = field(default_factory=list)
    overhang_tris: list[tuple[float, float, float]] = field(default_factory=list)


def _open_bm_copy(obj):
    import bmesh

    if obj.mode == "EDIT":
        bm_edit = bmesh.from_edit_mesh(obj.data)
        return bm_edit.copy()
    bm = bmesh.new()
    bm.from_mesh(obj.data)
    return bm


def analyze_object_diagnostics(
    obj,
    scene,
    min_wall_mm: float = DEFAULT_MIN_WALL_MM,
    overhang_angle_deg: float = DEFAULT_OVERHANG_ANGLE_DEG,
) -> DiagnosticsReport:
    """Inspect obj for non-manifold edges, inverted normals, thin walls, and overhangs (RF-07.2)."""
    from mathutils.bvhtree import BVHTree

    from ..geometry.manifold_guard import ensure_outward_normals_per_shell

    if obj is None or getattr(obj, "type", None) != "MESH":
        raise ValueError("Diagnostics target must be a Mesh object")

    scale_length = float(getattr(scene.unit_settings, "scale_length", 0.001))
    scale_mm = scale_to_millimeters(scale_length)
    if scale_mm <= 0.0:
        scale_mm = 1.0
    inv_scale = 1.0 / scale_mm

    report = DiagnosticsReport(
        object_name=obj.name,
        min_wall_mm=float(min_wall_mm),
        overhang_angle_deg=float(overhang_angle_deg),
    )

    bm_mm = _open_bm_copy(obj)
    bm_ref = None
    try:
        mw = obj.matrix_world
        neg_det = mw.determinant() < 0.0
        for v in bm_mm.verts:
            v.co = (mw @ v.co) * scale_mm
        if neg_det:
            for f in bm_mm.faces:
                f.normal_flip()
        bm_mm.normal_update()
        bm_mm.verts.ensure_lookup_table()
        bm_mm.edges.ensure_lookup_table()
        bm_mm.faces.ensure_lookup_table()
        bm_mm.faces.index_update()

        if len(bm_mm.faces) == 0:
            return report

        # 1. Non-manifold edges, boundary holes, and non-manifold vertices
        for edge in bm_mm.edges:
            if not edge.is_valid:
                continue
            link_count = len(edge.link_faces)
            if link_count == 1:
                report.boundary_edges += 1
            elif link_count != 2 or not edge.is_manifold:
                report.non_manifold_edges += 1
            if link_count != 2 or not edge.is_manifold:
                p0 = edge.verts[0].co * inv_scale
                p1 = edge.verts[1].co * inv_scale
                report.non_manifold_edge_coords.append((float(p0.x), float(p0.y), float(p0.z)))
                report.non_manifold_edge_coords.append((float(p1.x), float(p1.y), float(p1.z)))

        report.non_manifold_verts = sum(
            1 for v in bm_mm.verts if v.is_valid and not v.is_manifold
        )

        # 2. Inverted normals on closed shells compared against outward-oriented reference copy
        bm_ref = bm_mm.copy()
        bm_ref.faces.ensure_lookup_table()
        ensure_outward_normals_per_shell(bm_ref)
        bm_ref.normal_update()
        bm_ref.faces.ensure_lookup_table()

        inverted_face_indices: set[int] = set()
        for f_orig, f_ref in zip(bm_mm.faces, bm_ref.faces):
            if f_orig.is_valid and f_ref.is_valid:
                if f_orig.normal.dot(f_ref.normal) < 0.0:
                    inverted_face_indices.add(f_orig.index)
        report.inverted_faces = len(inverted_face_indices)

        # 3. Thin walls & Overhangs using loop triangles (safe for faces with bridge-edge holes)
        loop_tris = bm_mm.calc_loop_triangles()
        tris_by_face: dict[int, list] = {}
        for tri in loop_tris:
            tris_by_face.setdefault(tri[0].face.index, []).append(tri)

        bvh = BVHTree.FromBMesh(bm_mm)
        ray_eps = 1e-3
        thin_face_indices: set[int] = set()
        overhang_face_indices: set[int] = set()

        for face in bm_mm.faces:
            if not face.is_valid or face.calc_area() <= EPSILON_AREA:
                continue

            if is_overhang_face(
                face.normal.z,
                [v.co.z for v in face.verts],
                threshold_deg=overhang_angle_deg,
            ):
                overhang_face_indices.add(face.index)

            face_tris = tris_by_face.get(face.index, [])
            if not face_tris or min_wall_mm <= 0.0:
                continue

            # Pick up to 3 largest triangles so ray origins stay strictly inside the face
            scored_tris = []
            for tri in face_tris:
                a, b, c = tri[0].vert.co, tri[1].vert.co, tri[2].vert.co
                area2 = (b - a).cross(c - a).length
                if area2 > EPSILON_AREA:
                    scored_tris.append((area2, a, b, c))
            scored_tris.sort(key=lambda item: item[0], reverse=True)

            ray_dir = -face.normal.normalized()
            for _area2, a, b, c in scored_tris[:3]:
                centroid = (a + b + c) / 3.0
                origin = centroid + ray_dir * ray_eps
                hit_loc, hit_norm, hit_idx, hit_dist = bvh.ray_cast(
                    origin, ray_dir, float(min_wall_mm)
                )
                if hit_loc is not None and hit_idx != face.index:
                    if hit_norm is not None and hit_norm.dot(face.normal) < -0.5:
                        thickness = float(hit_dist) + ray_eps
                        if thickness < (float(min_wall_mm) - 1e-4):
                            thin_face_indices.add(face.index)
                            break

        report.thin_wall_faces = len(thin_face_indices)
        report.overhang_faces = len(overhang_face_indices)

        # 4. Build world-space scene triangles with tiny normal offset to avoid Z-fighting
        z_bias_mm = 0.02
        for face_idx, face_tris in tris_by_face.items():
            face = bm_mm.faces[face_idx]
            offset_scene = (face.normal.normalized() * z_bias_mm) * inv_scale
            coords_tri: list[tuple[float, float, float]] = []
            for tri in face_tris:
                for loop in tri:
                    pt = loop.vert.co * inv_scale + offset_scene
                    coords_tri.append((float(pt.x), float(pt.y), float(pt.z)))

            if face_idx in inverted_face_indices:
                report.inverted_tris.extend(coords_tri)
            if face_idx in thin_face_indices:
                report.thin_wall_tris.extend(coords_tri)
            if face_idx in overhang_face_indices:
                report.overhang_tris.extend(coords_tri)

        report.is_watertight = (
            len(bm_mm.faces) > 0
            and report.non_manifold_edges == 0
            and report.boundary_edges == 0
            and report.inverted_faces == 0
        )
        return report
    finally:
        if bm_ref is not None:
            bm_ref.free()
        bm_mm.free()
