# SPDX-License-Identifier: GPL-3.0-or-later
"""Headless tests: RF-06.1 Push-Pull, Through-Cut, Step Inward, Anti-Self-Intersection & Repeat."""

from __future__ import annotations

import math
import unittest

import bmesh
import bpy

from isosketch_3d.core.solid_manager import commit_bmesh, ensure_target_solid, open_bmesh
from isosketch_3d.geometry.auto_split import auto_split_polyline
from isosketch_3d.geometry.manifold_guard import check_manifold_status
from isosketch_3d.geometry.plane import LocalPlane
from isosketch_3d.geometry.push_pull import push_pull_face
from isosketch_3d.geometry.shapes_2d import create_circle, create_rectangle_by_size, offset_face
from isosketch_3d.operators.op_draw_2d import _discard_snapshot, _restore_object_mesh, _snapshot_object_mesh
from tests.headless.helpers import clear_scene


def _find_face_near_z(bm, target_z: float, min_nz: float = 0.99, smallest_area: bool = False):
    bm.faces.ensure_lookup_table()
    cands = []
    for f in bm.faces:
        if not f.is_valid:
            continue
        f.normal_update()
        if f.normal.z >= min_nz and abs(f.calc_center_median().z - target_z) <= 1e-2:
            cands.append(f)
    if not cands:
        return None
    cands.sort(key=lambda f: f.calc_area(), reverse=not smallest_area)
    return cands[0]


class TestPushPullBMesh(unittest.TestCase):
    def setUp(self) -> None:
        clear_scene()
        bpy.ops.isosketch.setup_mm()

    def test_isolated_2d_face_positive_and_negative_extrude(self) -> None:
        # Positive extrude: 40 x 30 mm -> +15 mm
        obj1 = ensure_target_solid(bpy.context)
        bm, is_edit = open_bmesh(obj1)
        res_rect = create_rectangle_by_size(bm, (0.0, 0.0, 0.0), 40.0, 30.0, LocalPlane.world_xy(0.0))
        res_pp = push_pull_face(bm, res_rect.created_faces[0], 15.0)
        self.assertEqual(res_pp.mode, "ISOLATED_2D")
        self.assertTrue(res_pp.manifold_status["is_watertight"])
        self.assertAlmostEqual(res_pp.manifold_status["signed_volume"], 18000.0, places=2)
        commit_bmesh(obj1, bm, is_edit)
        self.assertAlmostEqual(obj1.dimensions.x, 40.0, places=3)
        self.assertAlmostEqual(obj1.dimensions.y, 30.0, places=3)
        self.assertAlmostEqual(obj1.dimensions.z, 15.0, places=3)

        # Negative extrude on isolated 2D face: 20 x 20 mm -> -10 mm
        obj2 = ensure_target_solid(bpy.context, force_new=True)
        bm2, is_edit2 = open_bmesh(obj2)
        res_rect2 = create_rectangle_by_size(bm2, (0.0, 0.0, 0.0), 20.0, 20.0, LocalPlane.world_xy(0.0))
        res_pp2 = push_pull_face(bm2, res_rect2.created_faces[0], -10.0)
        self.assertEqual(res_pp2.mode, "ISOLATED_2D")
        self.assertTrue(res_pp2.manifold_status["is_watertight"])
        self.assertEqual(res_pp2.manifold_status["inverted_shells"], 0)
        self.assertAlmostEqual(res_pp2.manifold_status["signed_volume"], 4000.0, places=2)
        commit_bmesh(obj2, bm2, is_edit2)

    def test_full_face_slide_vs_new_section(self) -> None:
        obj = ensure_target_solid(bpy.context)
        bm, is_edit = open_bmesh(obj)
        res_rect = create_rectangle_by_size(bm, (0.0, 0.0, 0.0), 20.0, 20.0, LocalPlane.world_xy(0.0))
        push_pull_face(bm, res_rect.created_faces[0], 10.0)

        top = _find_face_near_z(bm, 10.0)
        res_slide = push_pull_face(bm, top, 5.0, new_section=False)
        self.assertEqual(res_slide.mode, "SLIDE")
        self.assertEqual(len(bm.faces), 6)
        self.assertTrue(res_slide.manifold_status["is_watertight"])
        self.assertAlmostEqual(res_slide.manifold_status["signed_volume"], 6000.0, places=2)

        top2 = _find_face_near_z(bm, 15.0)
        res_sec = push_pull_face(bm, top2, 5.0, new_section=True)
        self.assertEqual(res_sec.mode, "EXTRUDE")
        self.assertEqual(len(bm.faces), 10)
        self.assertTrue(res_sec.manifold_status["is_watertight"])
        self.assertAlmostEqual(res_sec.manifold_status["signed_volume"], 8000.0, places=2)
        commit_bmesh(obj, bm, is_edit)

    def test_offset_pocket_recess_exact_volume(self) -> None:
        # PRD 9.2 #2 + pocket: 40x30x15 mm, offset 3 mm (core 34x24 mm), pocket -10 mm
        obj = ensure_target_solid(bpy.context)
        bm, is_edit = open_bmesh(obj)
        r0 = create_rectangle_by_size(bm, (0.0, 0.0, 0.0), 40.0, 30.0, LocalPlane.world_xy(0.0))
        push_pull_face(bm, r0.created_faces[0], 15.0)

        top = _find_face_near_z(bm, 15.0)
        off_res, actual_off, clamped = offset_face(bm, top, 3.0)
        self.assertFalse(clamped)
        self.assertAlmostEqual(actual_off, 3.0, places=4)

        core = off_res.inner_faces[0]
        pp_pocket = push_pull_face(bm, core, -10.0)
        self.assertEqual(pp_pocket.mode, "POCKET")
        self.assertTrue(pp_pocket.manifold_status["is_watertight"])
        expected_vol = 40.0 * 30.0 * 15.0 - 34.0 * 24.0 * 10.0  # 18000 - 8160 = 9840 mm^3
        self.assertAlmostEqual(pp_pocket.manifold_status["signed_volume"], expected_vol, places=1)
        commit_bmesh(obj, bm, is_edit)

    def test_through_cut_circle_32s_prd_scenario(self) -> None:
        # PRD 9.2 #3: 40x30x15 mm, circle 32s radius 5 mm, push -15 mm (and over-push -20 mm)
        for push_d in (-15.0, -20.0):
            clear_scene()
            bpy.ops.isosketch.setup_mm()
            obj = ensure_target_solid(bpy.context)
            bm, is_edit = open_bmesh(obj)
            r0 = create_rectangle_by_size(bm, (0.0, 0.0, 0.0), 40.0, 30.0, LocalPlane.world_xy(0.0))
            push_pull_face(bm, r0.created_faces[0], 15.0)

            top_plane = LocalPlane.world_xy(15.0)
            c_res = create_circle(bm, (20.0, 15.0, 15.0), 5.0, 32, top_plane, obj=obj)
            circle_face = c_res.inner_faces[0]

            pp_cut = push_pull_face(bm, circle_face, push_d)
            self.assertTrue(pp_cut.did_through_cut, f"Expected through-cut for push_d={push_d}")
            self.assertEqual(pp_cut.mode, "THROUGH_CUT")
            self.assertTrue(pp_cut.manifold_status["is_watertight"], f"Status: {pp_cut.manifold_status}")
            self.assertEqual(pp_cut.manifold_status["non_manifold_edges"], 0)
            self.assertEqual(pp_cut.manifold_status["boundary_edges"], 0)
            self.assertEqual(pp_cut.manifold_status["internal_faces"], 0)

            poly32_area = 0.5 * 32 * (5.0 ** 2) * math.sin(2.0 * math.pi / 32)
            expected_vol = (40.0 * 30.0 - poly32_area) * 15.0
            self.assertAlmostEqual(pp_cut.manifold_status["signed_volume"], expected_vol, places=1)
            commit_bmesh(obj, bm, is_edit)

    def test_multiple_through_cuts_on_same_solid(self) -> None:
        obj = ensure_target_solid(bpy.context)
        bm, is_edit = open_bmesh(obj)
        r0 = create_rectangle_by_size(bm, (0.0, 0.0, 0.0), 60.0, 30.0, LocalPlane.world_xy(0.0))
        push_pull_face(bm, r0.created_faces[0], 12.0)

        top_plane = LocalPlane.world_xy(12.0)
        c1 = create_circle(bm, (15.0, 15.0, 12.0), 4.0, 24, top_plane, obj=obj)
        res1 = push_pull_face(bm, c1.inner_faces[0], -12.0)
        self.assertTrue(res1.did_through_cut)
        self.assertTrue(res1.manifold_status["is_watertight"])

        c2 = create_circle(bm, (45.0, 15.0, 12.0), 5.0, 24, top_plane, obj=obj)
        res2 = push_pull_face(bm, c2.inner_faces[0], -12.0)
        self.assertTrue(res2.did_through_cut)
        self.assertTrue(res2.manifold_status["is_watertight"], f"Status after 2nd cut: {res2.manifold_status}")

        a1 = 0.5 * 24 * (4.0 ** 2) * math.sin(2.0 * math.pi / 24)
        a2 = 0.5 * 24 * (5.0 ** 2) * math.sin(2.0 * math.pi / 24)
        expected_vol = (60.0 * 30.0 - a1 - a2) * 12.0
        self.assertAlmostEqual(res2.manifold_status["signed_volume"], expected_vol, places=1)
        commit_bmesh(obj, bm, is_edit)

    def test_tilted_45deg_through_cut(self) -> None:
        import mathutils

        obj = ensure_target_solid(bpy.context)
        bm, is_edit = open_bmesh(obj)
        bmesh.ops.create_cube(bm, size=40.0)
        bmesh.ops.rotate(
            bm,
            cent=(0.0, 0.0, 0.0),
            matrix=mathutils.Matrix.Rotation(math.radians(45.0), 3, "X"),
            verts=bm.verts[:],
        )
        bm.normal_update()
        bm.faces.ensure_lookup_table()
        target_face = bm.faces[0]
        tilted_plane = LocalPlane.from_bmesh_face(target_face)
        c_res = create_circle(bm, tilted_plane.origin, 5.0, 16, tilted_plane, obj=obj)
        res = push_pull_face(bm, c_res.inner_faces[0], -45.0)
        self.assertTrue(res.did_through_cut)
        self.assertTrue(res.manifold_status["is_watertight"], f"Tilted cut status: {res.manifold_status}")
        commit_bmesh(obj, bm, is_edit)

    def test_step_inward_chord_split_half(self) -> None:
        obj = ensure_target_solid(bpy.context)
        bm, is_edit = open_bmesh(obj)
        r0 = create_rectangle_by_size(bm, (0.0, 0.0, 0.0), 40.0, 20.0, LocalPlane.world_xy(0.0))
        push_pull_face(bm, r0.created_faces[0], 10.0)

        top_plane = LocalPlane.world_xy(10.0)
        split_res = auto_split_polyline(bm, [(20.0, 0.0, 10.0), (20.0, 20.0, 10.0)], top_plane)
        self.assertEqual(len(split_res.created_faces), 2)

        half_face = split_res.created_faces[0]
        res_step = push_pull_face(bm, half_face, -4.0)
        self.assertEqual(res_step.mode, "STEP_INWARD")
        self.assertTrue(res_step.manifold_status["is_watertight"], f"Step status: {res_step.manifold_status}")
        expected_vol = 40.0 * 20.0 * 10.0 - 20.0 * 20.0 * 4.0  # 8000 - 1600 = 6400
        self.assertAlmostEqual(res_step.manifold_status["signed_volume"], expected_vol, places=1)
        commit_bmesh(obj, bm, is_edit)

    def test_anti_self_intersection_clamp(self) -> None:
        # 1. Full top face cannot collapse box completely to zero volume
        obj = ensure_target_solid(bpy.context)
        bm, is_edit = open_bmesh(obj)
        r0 = create_rectangle_by_size(bm, (0.0, 0.0, 0.0), 20.0, 20.0, LocalPlane.world_xy(0.0))
        push_pull_face(bm, r0.created_faces[0], 10.0)
        top = _find_face_near_z(bm, 10.0)
        res_clamp = push_pull_face(bm, top, -20.0)
        self.assertTrue(res_clamp.clamped)
        self.assertEqual(res_clamp.limit_reason, "LIMIT_MIN_THICKNESS")
        self.assertTrue(res_clamp.manifold_status["is_watertight"])
        self.assertGreater(res_clamp.manifold_status["signed_volume"], 0.0)
        commit_bmesh(obj, bm, is_edit)

        # 2. Slanted opposing face prevents through-cut and clamps before obstruction
        clear_scene()
        obj2 = ensure_target_solid(bpy.context)
        bm2, is_edit2 = open_bmesh(obj2)
        bmesh.ops.create_cube(bm2, size=20.0)
        # Move verts at Z=-10 to slant bottom face: at X=-10 Z=-10, at X=+10 Z=0
        for v in bm2.verts:
            if v.co.z < 0.0 and v.co.x > 0.0:
                v.co.z = 0.0
        bm2.normal_update()
        top2 = _find_face_near_z(bm2, 10.0)
        off_res, _, _ = offset_face(bm2, top2, 3.0)
        core = off_res.inner_faces[0]
        res_obs = push_pull_face(bm2, core, -30.0)
        self.assertFalse(res_obs.did_through_cut)
        self.assertTrue(res_obs.clamped)
        self.assertEqual(res_obs.limit_reason, "LIMIT_OBSTRUCTION")
        self.assertTrue(res_obs.manifold_status["is_watertight"])
        commit_bmesh(obj2, bm2, is_edit2)

    def test_double_click_repeat_and_vcb_post_confirm(self) -> None:
        obj = ensure_target_solid(bpy.context)
        bm, is_edit = open_bmesh(obj)
        r1 = create_rectangle_by_size(bm, (0.0, 0.0, 0.0), 20.0, 10.0, LocalPlane.world_xy(0.0))
        res1 = push_pull_face(bm, r1.created_faces[0], 8.0)
        commit_bmesh(obj, bm, is_edit)

        bpy.context.scene.isosketch.last_push_pull_distance = res1.actual_distance

        # Second solid repeated with saved distance + post-confirm snapshot override to 12.0 mm
        obj2 = ensure_target_solid(bpy.context, force_new=True)
        bm2, is_edit2 = open_bmesh(obj2)
        create_rectangle_by_size(bm2, (0.0, 0.0, 0.0), 15.0, 15.0, LocalPlane.world_xy(0.0))
        commit_bmesh(obj2, bm2, is_edit2)

        snap = _snapshot_object_mesh(obj2)
        bm2, is_edit2 = open_bmesh(obj2)
        bm2.faces.ensure_lookup_table()
        push_pull_face(bm2, bm2.faces[0], bpy.context.scene.isosketch.last_push_pull_distance)
        commit_bmesh(obj2, bm2, is_edit2)
        self.assertAlmostEqual(obj2.dimensions.z, 8.0, places=3)

        # Post-confirm VCB resize to 12.0 mm
        _restore_object_mesh(snap)
        bm2, is_edit2 = open_bmesh(obj2)
        bm2.faces.ensure_lookup_table()
        res_post = push_pull_face(bm2, bm2.faces[0], 12.0)
        commit_bmesh(obj2, bm2, is_edit2)
        _discard_snapshot(snap)
        self.assertAlmostEqual(obj2.dimensions.z, 12.0, places=3)
        self.assertTrue(res_post.manifold_status["is_watertight"])
