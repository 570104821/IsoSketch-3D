# SPDX-License-Identifier: GPL-3.0-or-later
"""Headless test: RF-05 Auto-Split Coplanar BMesh invariants across all topological cases."""

from __future__ import annotations

import math
import unittest

import bmesh
import bpy

from isosketch_3d.core.solid_manager import commit_bmesh, ensure_target_solid, open_bmesh
from isosketch_3d.geometry.auto_split import auto_split_polyline
from isosketch_3d.geometry.manifold_guard import check_manifold_status
from isosketch_3d.geometry.plane import LocalPlane
from isosketch_3d.geometry.shapes_2d import create_circle, create_rectangle, create_rectangle_by_size
from tests.headless.helpers import clear_scene


def _make_box_obj(sx: float, sy: float, sz: float):
    obj = ensure_target_solid(bpy.context)
    bm, is_edit = open_bmesh(obj)
    bmesh.ops.create_cube(bm, size=1.0)
    for v in bm.verts:
        v.co.x *= sx
        v.co.y *= sy
        v.co.z = (v.co.z + 0.5) * sz  # Z in [0, sz]
    commit_bmesh(obj, bm, is_edit)
    return obj


class TestAutoSplitBMesh(unittest.TestCase):
    def setUp(self) -> None:
        clear_scene()
        bpy.ops.isosketch.setup_mm()

    def test_standalone_rectangle_exact_dimensions(self) -> None:
        obj = ensure_target_solid(bpy.context)
        bm, is_edit = open_bmesh(obj)
        res = create_rectangle_by_size(bm, (0.0, 0.0, 0.0), 40.0, 25.0, LocalPlane.world_xy(0.0))
        self.assertEqual(len(res.created_faces), 1)
        self.assertAlmostEqual(res.created_faces[0].calc_area(), 1000.0, places=4)
        commit_bmesh(obj, bm, is_edit)
        self.assertAlmostEqual(obj.dimensions.x, 40.0, places=4)
        self.assertAlmostEqual(obj.dimensions.y, 25.0, places=4)

    def test_internal_rectangle_on_box_watertight(self) -> None:
        # Box 50 x 50 x 10 mm -> top face at Z=10
        obj = _make_box_obj(50.0, 50.0, 10.0)
        bm, is_edit = open_bmesh(obj)
        top_plane = LocalPlane.world_xy(10.0)
        res = create_rectangle(bm, (-10.0, -5.0, 10.0), (10.0, 5.0, 10.0), top_plane)

        self.assertEqual(len(res.inner_faces), 1)
        self.assertEqual(len(res.outer_faces), 2)
        self.assertAlmostEqual(res.inner_faces[0].calc_area(), 200.0, places=4)
        self.assertAlmostEqual(sum(f.calc_area() for f in res.outer_faces), 2500.0 - 200.0, places=4)

        status = check_manifold_status(bm)
        self.assertTrue(status["is_watertight"], f"Expected watertight box after auto-split: {status}")
        self.assertEqual(status["non_manifold_edges"], 0)
        self.assertEqual(status["boundary_edges"], 0)
        commit_bmesh(obj, bm, is_edit)

    def test_circle_32s_and_hexagon_6s_on_box(self) -> None:
        obj = _make_box_obj(60.0, 60.0, 10.0)
        bm, is_edit = open_bmesh(obj)
        top_plane = LocalPlane.world_xy(10.0)

        res32 = create_circle(bm, (-12.0, 0.0, 10.0), 5.0, 32, top_plane, obj=obj)
        self.assertEqual(len(res32.inner_faces), 1)
        expected_32_area = 0.5 * 32 * (5.0 ** 2) * math.sin(2.0 * math.pi / 32)
        self.assertAlmostEqual(res32.inner_faces[0].calc_area(), expected_32_area, places=3)

        # Second hole on already-split top face: hexagon 6s
        res6 = create_circle(bm, (12.0, 0.0, 10.0), 4.0, 6, top_plane, obj=obj)
        self.assertEqual(len(res6.inner_faces), 1)
        expected_6_area = 0.5 * 6 * (4.0 ** 2) * math.sin(2.0 * math.pi / 6)
        self.assertAlmostEqual(res6.inner_faces[0].calc_area(), expected_6_area, places=3)

        status = check_manifold_status(bm)
        self.assertTrue(status["is_watertight"], f"Expected watertight after 2 holes: {status}")
        commit_bmesh(obj, bm, is_edit)
        self.assertIn("isosketch_circles", obj)

    def test_chord_line_and_edge_touching_rectangle_split(self) -> None:
        obj = _make_box_obj(40.0, 40.0, 10.0)
        bm, is_edit = open_bmesh(obj)
        top_plane = LocalPlane.world_xy(10.0)

        # Chord across top face from X=-20 to X=+20 at Y=0
        res_line = auto_split_polyline(bm, [(-20.0, 0.0, 10.0), (20.0, 0.0, 10.0)], top_plane)
        self.assertEqual(len(res_line.created_faces), 2)
        for f in res_line.created_faces:
            self.assertAlmostEqual(f.calc_area(), 800.0, places=4)
        self.assertTrue(check_manifold_status(bm)["is_watertight"])

        # Rectangle touching outer edge X=-20 and crossing chord Y=0
        res_rect = create_rectangle(bm, (-20.0, -5.0, 10.0), (0.0, 5.0, 10.0), top_plane)
        self.assertGreaterEqual(len(res_rect.inner_faces), 2)
        self.assertTrue(check_manifold_status(bm)["is_watertight"])
        commit_bmesh(obj, bm, is_edit)

    def test_tilted_45deg_face_auto_split(self) -> None:
        obj = ensure_target_solid(bpy.context)
        bm, is_edit = open_bmesh(obj)
        bmesh.ops.create_cube(bm, size=40.0)
        bm.faces.ensure_lookup_table()
        # Rotate whole cube 45 deg around X so faces are tilted
        rot = math.radians(45.0)
        import mathutils
        bmesh.ops.rotate(bm, cent=(0.0, 0.0, 0.0), matrix=mathutils.Matrix.Rotation(rot, 3, "X"), verts=bm.verts[:])
        bm.normal_update()

        target_face = bm.faces[0]
        tilted_plane = LocalPlane.from_bmesh_face(target_face)
        res = create_circle(bm, tilted_plane.origin, 5.0, 24, tilted_plane, obj=obj)
        self.assertEqual(len(res.inner_faces), 1)
        self.assertTrue(check_manifold_status(bm)["is_watertight"])
        commit_bmesh(obj, bm, is_edit)
