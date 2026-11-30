# SPDX-License-Identifier: GPL-3.0-or-later
"""Headless tests: RF-06.2 Chamfer/Fillet Bevel, RF-07.1 Manifold Guard, E2E Functional Part & Undo."""

from __future__ import annotations

import math
import unittest

import bmesh
import bpy

from isosketch_3d.core.solid_manager import commit_bmesh, ensure_target_solid, open_bmesh
from isosketch_3d.geometry.bevel_ops import bevel_edges, bevel_face_perimeter
from isosketch_3d.geometry.manifold_guard import check_manifold_status, sanitize_bmesh
from isosketch_3d.geometry.plane import LocalPlane
from isosketch_3d.geometry.push_pull import push_pull_face
from isosketch_3d.geometry.shapes_2d import create_circle, create_rectangle_by_size, offset_face
from tests.headless.helpers import clear_scene


def _find_face_by_normal(bm, nx: float, ny: float, nz: float, tol: float = 0.99):
    bm.faces.ensure_lookup_table()
    for f in bm.faces:
        if not f.is_valid:
            continue
        f.normal_update()
        dot = f.normal.x * nx + f.normal.y * ny + f.normal.z * nz
        if dot >= tol:
            return f
    return None


class TestBevelAndManifold(unittest.TestCase):
    def setUp(self) -> None:
        clear_scene()
        bpy.ops.isosketch.setup_mm()

    def test_chamfer_45_deg_on_top_face_prd_scenario(self) -> None:
        # PRD 9.2 #4: 40x30x15 mm box, 1.0 mm 45-degree chamfer on top perimeter
        obj = ensure_target_solid(bpy.context)
        bm, is_edit = open_bmesh(obj)
        r0 = create_rectangle_by_size(bm, (0.0, 0.0, 0.0), 40.0, 30.0, LocalPlane.world_xy(0.0))
        push_pull_face(bm, r0.created_faces[0], 15.0)

        top = _find_face_by_normal(bm, 0.0, 0.0, 1.0)
        res = bevel_face_perimeter(bm, top, offset=1.0, segments=1)
        self.assertTrue(res.is_chamfer)
        self.assertEqual(res.segments, 1)
        self.assertFalse(res.clamped)
        self.assertTrue(res.manifold_status["is_watertight"])
        self.assertEqual(res.manifold_status["non_manifold_edges"], 0)
        self.assertEqual(res.manifold_status["boundary_edges"], 0)

        # Verify 45-degree angle on chamfer faces (normal z ~= 1/sqrt(2))
        chamfer_faces = [f for f in res.created_faces if len(f.verts) == 4]
        self.assertEqual(len(chamfer_faces), 4)
        for cf in chamfer_faces:
            cf.normal_update()
            self.assertAlmostEqual(cf.normal.z, 1.0 / math.sqrt(2.0), places=3)

        commit_bmesh(obj, bm, is_edit)

    def test_fillet_multi_segment_and_single_edge(self) -> None:
        obj = ensure_target_solid(bpy.context)
        bm, is_edit = open_bmesh(obj)
        r0 = create_rectangle_by_size(bm, (0.0, 0.0, 0.0), 30.0, 30.0, LocalPlane.world_xy(0.0))
        push_pull_face(bm, r0.created_faces[0], 20.0)

        top = _find_face_by_normal(bm, 0.0, 0.0, 1.0)
        res_single = bevel_edges(bm, [list(top.edges)[0]], offset=2.0, segments=4)
        self.assertFalse(res_single.is_chamfer)
        self.assertEqual(res_single.segments, 4)
        self.assertTrue(res_single.manifold_status["is_watertight"])

        bot = _find_face_by_normal(bm, 0.0, 0.0, -1.0)
        res_ring = bevel_face_perimeter(bm, bot, offset=1.5, segments=8)
        self.assertEqual(res_ring.segments, 8)
        self.assertTrue(res_ring.manifold_status["is_watertight"])
        commit_bmesh(obj, bm, is_edit)

    def test_bevel_coplanar_region_with_through_hole(self) -> None:
        obj = ensure_target_solid(bpy.context)
        bm, is_edit = open_bmesh(obj)
        r0 = create_rectangle_by_size(bm, (0.0, 0.0, 0.0), 40.0, 40.0, LocalPlane.world_xy(0.0))
        push_pull_face(bm, r0.created_faces[0], 15.0)
        c0 = create_circle(bm, (20.0, 20.0, 15.0), 5.0, 16, LocalPlane.world_xy(15.0), obj=obj)
        push_pull_face(bm, c0.inner_faces[0], -15.0)

        # Top face is split into 2 coplanar outer faces by 2 bridge edges
        top_part = _find_face_by_normal(bm, 0.0, 0.0, 1.0)
        res = bevel_face_perimeter(bm, top_part, offset=1.0, segments=1, include_coplanar_region=True)
        self.assertTrue(res.manifold_status["is_watertight"], f"Status: {res.manifold_status}")
        self.assertEqual(res.manifold_status["non_manifold_edges"], 0)
        self.assertGreater(res.beveled_edge_count, 4)  # outer 4 edges + inner hole edges
        commit_bmesh(obj, bm, is_edit)

    def test_bevel_excessive_offset_clamping(self) -> None:
        obj = ensure_target_solid(bpy.context)
        bm, is_edit = open_bmesh(obj)
        r0 = create_rectangle_by_size(bm, (0.0, 0.0, 0.0), 10.0, 10.0, LocalPlane.world_xy(0.0))
        push_pull_face(bm, r0.created_faces[0], 10.0)

        top = _find_face_by_normal(bm, 0.0, 0.0, 1.0)
        res = bevel_face_perimeter(bm, top, offset=20.0, segments=1, clamp_overlap=True)
        self.assertTrue(res.clamped)
        self.assertTrue(res.manifold_status["is_watertight"], f"Clamped bevel status: {res.manifold_status}")
        self.assertEqual(res.manifold_status["short_edges"], 0)
        self.assertEqual(res.manifold_status["degenerate_faces"], 0)
        self.assertGreater(res.manifold_status["signed_volume"], 0.0)
        commit_bmesh(obj, bm, is_edit)

    def test_manifold_guard_stress_cleanup(self) -> None:
        obj = ensure_target_solid(bpy.context)
        bm, is_edit = open_bmesh(obj)
        bmesh.ops.create_cube(bm, size=20.0)
        bm.verts.ensure_lookup_table()
        bm.faces.ensure_lookup_table()

        # 1. Invert all normals
        for f in bm.faces:
            f.normal_flip()

        # 2. Add internal partition face splitting the cube at Z=0
        p_verts = [
            bm.verts.new((-10.0, -10.0, 0.0)),
            bm.verts.new((10.0, -10.0, 0.0)),
            bm.verts.new((10.0, 10.0, 0.0)),
            bm.verts.new((-10.0, 10.0, 0.0)),
        ]
        bm.faces.new(p_verts)

        # 3. Add degenerate zero-area face and loose edge/vert
        d0 = bm.verts.new((0.0, 0.0, 10.0))
        d1 = bm.verts.new((0.0, 0.0, 10.0 + 1e-8))
        d2 = bm.verts.new((1e-8, 0.0, 10.0))
        bm.faces.new([d0, d1, d2])
        lv0 = bm.verts.new((50.0, 50.0, 50.0))
        lv1 = bm.verts.new((60.0, 50.0, 50.0))
        bm.edges.new((lv0, lv1))
        bm.verts.new((70.0, 70.0, 70.0))

        # 4. Duplicate near-coincident vertex within EPSILON_DIST (5e-5 < 1e-4)
        bm.verts.new((-10.0, -10.0, 10.0 + 5e-5))

        status = sanitize_bmesh(bm, preserve_open_wires=False, recalc_normals_if_closed=True)
        self.assertTrue(status["is_watertight"], f"Expected full recovery: {status}")
        self.assertEqual(status["non_manifold_edges"], 0)
        self.assertEqual(status["boundary_edges"], 0)
        self.assertEqual(status["internal_faces"], 0)
        self.assertEqual(status["loose_edges"], 0)
        self.assertEqual(status["loose_verts"], 0)
        self.assertEqual(status["degenerate_faces"], 0)
        self.assertEqual(status["inverted_shells"], 0)
        self.assertAlmostEqual(status["signed_volume"], 8000.0, places=2)
        commit_bmesh(obj, bm, is_edit)

    def test_end_to_end_functional_enclosure_part(self) -> None:
        # PRD 3.1 Marcos journey: 80x50x30 mm box, offset 2.4 mm + pocket -27.6 mm,
        # side wall circle R=4 mm through-cut, base 45-deg chamfer 1.0 mm
        obj = ensure_target_solid(bpy.context)
        bm, is_edit = open_bmesh(obj)

        # Step 1: 80 x 50 mm base -> Push-Pull +30 mm
        r0 = create_rectangle_by_size(bm, (0.0, 0.0, 0.0), 80.0, 50.0, LocalPlane.world_xy(0.0))
        res_extrude = push_pull_face(bm, r0.created_faces[0], 30.0)
        self.assertTrue(res_extrude.manifold_status["is_watertight"])

        # Step 2: Offset top face 2.4 mm -> Push-Pull -27.6 mm cavity
        top = _find_face_by_normal(bm, 0.0, 0.0, 1.0)
        off_res, _, _ = offset_face(bm, top, 2.4)
        res_cavity = push_pull_face(bm, off_res.inner_faces[0], -27.6)
        self.assertTrue(res_cavity.manifold_status["is_watertight"])

        # Step 3: Side wall (+X at x=80) circle radius 4 mm (32s) -> Through-Cut across 2.4 mm wall
        side_x = _find_face_by_normal(bm, 1.0, 0.0, 0.0)
        self.assertIsNotNone(side_x)
        side_plane = LocalPlane.from_bmesh_face(side_x)
        hole_center = (80.0, 25.0, 15.0)
        c_res = create_circle(bm, hole_center, 4.0, 32, side_plane, obj=obj)
        res_hole = push_pull_face(bm, c_res.inner_faces[0], -10.0)
        self.assertTrue(res_hole.did_through_cut)
        self.assertTrue(res_hole.manifold_status["is_watertight"], f"After side hole: {res_hole.manifold_status}")

        # Step 4: Bottom base 45-degree chamfer 1.0 mm
        bot = _find_face_by_normal(bm, 0.0, 0.0, -1.0)
        res_chamfer = bevel_face_perimeter(bm, bot, offset=1.0, segments=1)
        self.assertTrue(res_chamfer.manifold_status["is_watertight"], f"Final part: {res_chamfer.manifold_status}")
        self.assertEqual(res_chamfer.manifold_status["non_manifold_edges"], 0)
        self.assertEqual(res_chamfer.manifold_status["boundary_edges"], 0)
        self.assertEqual(res_chamfer.manifold_status["internal_faces"], 0)

        commit_bmesh(obj, bm, is_edit)
        self.assertAlmostEqual(obj.dimensions.x, 80.0, places=3)
        self.assertAlmostEqual(obj.dimensions.y, 50.0, places=3)
        self.assertAlmostEqual(obj.dimensions.z, 30.0, places=3)

    def test_native_undo_step_reverts_3d_operation(self) -> None:
        # RNF-03: validate native Blender undo stack restores pre-Push-Pull topology atomically
        bpy.context.preferences.edit.use_global_undo = True
        bpy.ops.ed.undo_push(message="Initial Empty Scene")

        obj = ensure_target_solid(bpy.context)
        obj_name = obj.name
        bm, is_edit = open_bmesh(obj)
        create_rectangle_by_size(bm, (0.0, 0.0, 0.0), 20.0, 20.0, LocalPlane.world_xy(0.0))
        commit_bmesh(obj, bm, is_edit)
        bpy.ops.ed.undo_push(message="Before Push-Pull")

        self.assertEqual(len(obj.data.polygons), 1)

        bm2, is_edit2 = open_bmesh(obj)
        bm2.faces.ensure_lookup_table()
        push_pull_face(bm2, bm2.faces[0], 12.0)
        commit_bmesh(obj, bm2, is_edit2)
        bpy.ops.ed.undo_push(message="After Push-Pull")

        self.assertEqual(len(obj.data.polygons), 6)
        self.assertAlmostEqual(obj.dimensions.z, 12.0, places=3)

        bpy.ops.ed.undo()
        # Re-fetch object reference because Blender global undo reloads DNA/RNA blocks
        obj_restored = bpy.data.objects[obj_name]
        self.assertEqual(len(obj_restored.data.polygons), 1)
        self.assertAlmostEqual(obj_restored.dimensions.z, 0.0, places=3)
