# SPDX-License-Identifier: GPL-3.0-or-later
"""Headless test: Offset, Tape/Guides, VCB integration, post-confirm snapshot, and Undo."""

from __future__ import annotations

import unittest

import bmesh
import bpy

from isosketch_3d.core.solid_manager import add_guide_line, clear_guides, commit_bmesh, ensure_target_solid, get_guides, open_bmesh
from isosketch_3d.core.vcb import parse_vcb_input
from isosketch_3d.geometry.manifold_guard import check_manifold_status
from isosketch_3d.geometry.plane import LocalPlane
from isosketch_3d.geometry.shapes_2d import create_rectangle_by_size, offset_face
from isosketch_3d.operators.op_draw_2d import _discard_snapshot, _restore_object_mesh, _snapshot_object_mesh
from tests.headless.helpers import clear_scene


class TestShapes2DAndOps(unittest.TestCase):
    def setUp(self) -> None:
        clear_scene()
        bpy.ops.isosketch.setup_mm()

    def test_offset_2mm_on_20x20_and_clamping(self) -> None:
        obj = ensure_target_solid(bpy.context)
        bm, is_edit = open_bmesh(obj)
        res_rect = create_rectangle_by_size(bm, (0.0, 0.0, 0.0), 20.0, 20.0, LocalPlane.world_xy(0.0))
        face = res_rect.created_faces[0]

        res_off, actual_d, clamped = offset_face(bm, face, 2.0)
        self.assertFalse(clamped)
        self.assertAlmostEqual(actual_d, 2.0, places=5)
        self.assertEqual(len(res_off.inner_faces), 1)
        self.assertAlmostEqual(res_off.inner_faces[0].calc_area(), 256.0, places=3)  # 16 x 16
        self.assertAlmostEqual(sum(f.calc_area() for f in res_off.outer_faces), 400.0 - 256.0, places=3)
        self.assertEqual(check_manifold_status(bm)["non_manifold_edges"], 0)

        # Excessive offset 15.0 mm on 16x16 core -> safely clamped (< 8.0 mm)
        core_face = res_off.inner_faces[0]
        res_clamp, used_c, was_clamped = offset_face(bm, core_face, 15.0)
        self.assertTrue(was_clamped)
        self.assertLess(used_c, 8.0)
        self.assertGreater(len(res_clamp.inner_faces), 0)
        self.assertEqual(check_manifold_status(bm)["non_manifold_edges"], 0)
        commit_bmesh(obj, bm, is_edit)

    def test_guides_are_non_mesh_and_clearable(self) -> None:
        scene = bpy.context.scene
        before_meshes = len(bpy.data.meshes)
        add_guide_line(scene, (0.0, 0.0, 0.0), (0.0, 25.0, 0.0), is_infinite=True)
        add_guide_line(scene, (10.0, 0.0, 0.0), (10.0, 25.0, 0.0), is_infinite=False)
        self.assertEqual(len(get_guides(scene)), 2)
        self.assertEqual(len(bpy.data.meshes), before_meshes)

        res = bpy.ops.isosketch.clear_guides()
        self.assertEqual(res, {"FINISHED"})
        self.assertEqual(len(get_guides(scene)), 0)

    def test_vcb_driven_rect_and_post_confirm_restore(self) -> None:
        obj = ensure_target_solid(bpy.context)
        snap = _snapshot_object_mesh(obj)

        # Initial commit via VCB "40,25"
        parsed1 = parse_vcb_input("40,25", expect_pair=True)
        bm, is_edit = open_bmesh(obj)
        create_rectangle_by_size(bm, (0.0, 0.0, 0.0), parsed1.values[0], parsed1.values[1], LocalPlane.world_xy(0.0))
        commit_bmesh(obj, bm, is_edit)
        self.assertAlmostEqual(obj.dimensions.x, 40.0, places=4)
        self.assertAlmostEqual(obj.dimensions.y, 25.0, places=4)

        # Post-confirm edit via VCB "60;15" restoring snapshot cleanly
        _restore_object_mesh(snap)
        parsed2 = parse_vcb_input("60;15", expect_pair=True)
        bm, is_edit = open_bmesh(obj)
        create_rectangle_by_size(bm, (0.0, 0.0, 0.0), parsed2.values[0], parsed2.values[1], LocalPlane.world_xy(0.0))
        commit_bmesh(obj, bm, is_edit)
        _discard_snapshot(snap)
        self.assertAlmostEqual(obj.dimensions.x, 60.0, places=4)
        self.assertAlmostEqual(obj.dimensions.y, 15.0, places=4)
