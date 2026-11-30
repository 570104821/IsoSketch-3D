# SPDX-License-Identifier: GPL-3.0-or-later
"""Headless integration tests for 3D print diagnostics, auto-repair, and 1:1 STL/3MF export (RF-07)."""

from __future__ import annotations

import math
import os
import tempfile
import unittest

import bmesh
import bpy

from isosketch_3d.core.scene_setup import setup_millimeters_scene
from isosketch_3d.core.solid_manager import add_guide_line, create_new_solid
from isosketch_3d.geometry.bevel_ops import bevel_face_perimeter
from isosketch_3d.geometry.manifold_guard import check_manifold_status
from isosketch_3d.geometry.plane import LocalPlane
from isosketch_3d.geometry.push_pull import push_pull_face
from isosketch_3d.geometry.shapes_2d import create_circle, create_rectangle_by_size, offset_face
from isosketch_3d.print3d import (
    analyze_object_diagnostics,
    export_3mf_1to1,
    export_stl_1to1,
    parse_3mf_package,
)
from tests.headless.helpers import clear_scene


def _make_box_solid(name_prefix: str, sx: float, sy: float, sz: float, origin=(0.0, 0.0, 0.0)):
    obj = create_new_solid(bpy.context, name_prefix=name_prefix)
    bm = bmesh.new()
    ox, oy, oz = origin
    v0 = bm.verts.new((ox, oy, oz))
    v1 = bm.verts.new((ox + sx, oy, oz))
    v2 = bm.verts.new((ox + sx, oy + sy, oz))
    v3 = bm.verts.new((ox, oy + sy, oz))
    face = bm.faces.new([v0, v1, v2, v3])
    bm.normal_update()
    push_pull_face(bm, face, sz)
    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()
    return obj


def _object_bbox_dims(obj) -> tuple[float, float, float]:
    xs = [v.co.x for v in obj.data.vertices]
    ys = [v.co.y for v in obj.data.vertices]
    zs = [v.co.z for v in obj.data.vertices]
    return (max(xs) - min(xs), max(ys) - min(ys), max(zs) - min(zs))


class TestPrint3DDiagnosticsAndExport(unittest.TestCase):
    def setUp(self) -> None:
        clear_scene()
        setup_millimeters_scene(bpy.context)

    def tearDown(self) -> None:
        clear_scene()

    def test_diagnostics_clean_solid_no_false_positives(self) -> None:
        box = _make_box_solid("CleanBox_", 30.0, 20.0, 10.0, origin=(0.0, 0.0, 0.0))
        report = analyze_object_diagnostics(
            box, bpy.context.scene, min_wall_mm=0.8, overhang_angle_deg=45.0
        )
        self.assertTrue(report.is_watertight)
        self.assertEqual(report.non_manifold_edges, 0)
        self.assertEqual(report.boundary_edges, 0)
        self.assertEqual(report.inverted_faces, 0)
        self.assertEqual(report.thin_wall_faces, 0)
        self.assertEqual(report.overhang_faces, 0)

    def test_diagnostics_open_hole_and_auto_repair_with_undo(self) -> None:
        bpy.context.preferences.edit.use_global_undo = True
        box = _make_box_solid("BrokenBox_", 20.0, 20.0, 10.0)
        box_name = box.name
        bm = bmesh.new()
        bm.from_mesh(box.data)
        bm.faces.ensure_lookup_table()
        # Remove top face (z=10) to create open planar hole
        top_faces = [f for f in bm.faces if f.normal.z > 0.9]
        self.assertEqual(len(top_faces), 1)
        bm.faces.remove(top_faces[0])
        # Add loose edge & loose vertex + duplicate vertex
        lv0 = bm.verts.new((50.0, 50.0, 0.0))
        lv1 = bm.verts.new((60.0, 50.0, 0.0))
        bm.edges.new((lv0, lv1))
        bm.verts.new((70.0, 70.0, 0.0))
        bm.verts.new((0.0, 0.0, 0.0))
        bm.to_mesh(box.data)
        bm.free()
        box.data.update()

        bpy.ops.ed.undo_push(message="Before Auto-Repair")

        report_before = analyze_object_diagnostics(box, bpy.context.scene)
        self.assertFalse(report_before.is_watertight)
        self.assertEqual(report_before.boundary_edges, 4)

        res = bpy.ops.isosketch.auto_repair("EXEC_DEFAULT", True)
        self.assertEqual(res, {"FINISHED"})
        self.assertTrue(bpy.context.scene.isosketch.diag_is_watertight)

        report_after = analyze_object_diagnostics(bpy.data.objects[box_name], bpy.context.scene)
        self.assertTrue(report_after.is_watertight)
        self.assertEqual(report_after.boundary_edges, 0)
        self.assertEqual(report_after.non_manifold_edges, 0)

        # UNDO restores broken state cleanly
        bpy.ops.ed.undo()
        box_undone = bpy.data.objects[box_name]
        report_undone = analyze_object_diagnostics(box_undone, bpy.context.scene)
        self.assertFalse(report_undone.is_watertight)
        self.assertEqual(report_undone.boundary_edges, 4)

    def test_diagnostics_inverted_normals_and_auto_repair(self) -> None:
        box = _make_box_solid("InvertedBox_", 20.0, 20.0, 10.0)
        bm = bmesh.new()
        bm.from_mesh(box.data)
        for f in bm.faces:
            f.normal_flip()
        bm.normal_update()
        bm.to_mesh(box.data)
        bm.free()
        box.data.update()

        report_before = analyze_object_diagnostics(box, bpy.context.scene)
        self.assertFalse(report_before.is_watertight)
        self.assertEqual(report_before.inverted_faces, 6)
        self.assertGreater(len(report_before.inverted_tris), 0)

        bpy.ops.isosketch.auto_repair()
        report_after = analyze_object_diagnostics(box, bpy.context.scene)
        self.assertTrue(report_after.is_watertight)
        self.assertEqual(report_after.inverted_faces, 0)

        bm_chk = bmesh.new()
        bm_chk.from_mesh(box.data)
        status = check_manifold_status(bm_chk)
        bm_chk.free()
        self.assertTrue(status["is_watertight"])
        self.assertGreater(status["signed_volume"], 0.0)

    def test_diagnostics_thin_wall_detection(self) -> None:
        thin = _make_box_solid("ThinWall_", 30.0, 0.6, 10.0)
        report_strict = analyze_object_diagnostics(thin, bpy.context.scene, min_wall_mm=0.8)
        self.assertGreaterEqual(report_strict.thin_wall_faces, 2)
        self.assertGreater(len(report_strict.thin_wall_tris), 0)

        report_relaxed = analyze_object_diagnostics(thin, bpy.context.scene, min_wall_mm=0.4)
        self.assertEqual(report_relaxed.thin_wall_faces, 0)

    def test_diagnostics_overhang_detection_and_build_plate_exclusion(self) -> None:
        # Elevated horizontal block floating at z=5 mm -> bottom face is 90 deg overhang
        tab = _make_box_solid("OverhangTab_", 20.0, 20.0, 5.0, origin=(0.0, 0.0, 5.0))
        report = analyze_object_diagnostics(tab, bpy.context.scene, overhang_angle_deg=45.0)
        self.assertEqual(report.overhang_faces, 1)
        self.assertGreater(len(report.overhang_tris), 0)

        # Build a slanted 60-degree overhang vs 45-degree chamfer on Z=0
        slanted = create_new_solid(bpy.context, name_prefix="Slanted_")
        bm = bmesh.new()
        # Extrude a trapezoid where top extends outward at 60 deg from vertical: dx/dz = tan(60 deg)
        dx60 = 10.0 * math.tan(math.radians(60.0))
        v0 = bm.verts.new((0.0, 0.0, 0.0))
        v1 = bm.verts.new((10.0, 0.0, 0.0))
        v2 = bm.verts.new((10.0 + dx60, 0.0, 10.0))
        v3 = bm.verts.new((0.0, 0.0, 10.0))
        f_front = bm.faces.new([v0, v1, v2, v3])
        bm.normal_update()
        push_pull_face(bm, f_front, 10.0)
        bm.to_mesh(slanted.data)
        bm.free()
        slanted.data.update()

        rep_slanted = analyze_object_diagnostics(slanted, bpy.context.scene, overhang_angle_deg=45.0)
        # Only the 60-deg slanted face is an overhang; the base at z=0 is excluded
        self.assertEqual(rep_slanted.overhang_faces, 1)

    def test_export_stl_1to1_mm_and_meters_scale_and_no_guides(self) -> None:
        box = _make_box_solid("CubeSTL_", 30.0, 20.0, 10.0)
        add_guide_line(bpy.context.scene, (0.0, 0.0, 0.0), (100.0, 0.0, 0.0), is_infinite=True)
        bpy.context.scene.isosketch.show_printer_volume = True

        # Non-exportable mesh marked as guide must also be excluded even in ALL scope
        guide_obj = _make_box_solid("GuideProxy_", 99.0, 99.0, 99.0)
        guide_obj["isosketch_guide"] = True

        bpy.ops.object.select_all(action="DESELECT")
        box.select_set(True)
        bpy.context.view_layer.objects.active = box

        with tempfile.TemporaryDirectory() as tmpdir:
            bin_path = os.path.join(tmpdir, "cube_bin.stl")
            res_bin = export_stl_1to1(bpy.context, bin_path, scope="ALL", ascii_format=False)
            self.assertEqual(res_bin["object_count"], 1)
            self.assertEqual(res_bin["objects"], [box.name])
            self.assertAlmostEqual(res_bin["scale_to_mm"], 1.0, places=6)

            # Reimport into clean scene with global_scale=1.0 (1 STL unit = 1 mm)
            clear_scene()
            bpy.ops.wm.stl_import(filepath=bin_path, global_scale=1.0, use_scene_unit=False)
            imported = bpy.context.selected_objects[0]
            dims = _object_bbox_dims(imported)
            self.assertAlmostEqual(dims[0], 30.0, delta=1e-3)
            self.assertAlmostEqual(dims[1], 20.0, delta=1e-3)
            self.assertAlmostEqual(dims[2], 10.0, delta=1e-3)

            # Test ASCII STL under meters scene (scale_length = 1.0 -> cube 0.03 x 0.02 x 0.01 BU = 30 x 20 x 10 mm)
            clear_scene()
            bpy.context.scene.unit_settings.system = "METRIC"
            bpy.context.scene.unit_settings.length_unit = "METERS"
            bpy.context.scene.unit_settings.scale_length = 1.0
            meter_box = _make_box_solid("MeterBox_", 0.03, 0.02, 0.01)
            ascii_path = os.path.join(tmpdir, "cube_ascii.stl")
            res_ascii = export_stl_1to1(bpy.context, ascii_path, scope="SELECTED", ascii_format=True)
            self.assertAlmostEqual(res_ascii["scale_to_mm"], 1000.0, places=6)

            clear_scene()
            bpy.ops.wm.stl_import(filepath=ascii_path, global_scale=1.0, use_scene_unit=False)
            imported_m = bpy.context.selected_objects[0]
            dims_m = _object_bbox_dims(imported_m)
            self.assertAlmostEqual(dims_m[0], 30.0, delta=1e-3)
            self.assertAlmostEqual(dims_m[1], 20.0, delta=1e-3)
            self.assertAlmostEqual(dims_m[2], 10.0, delta=1e-3)

    def test_export_3mf_1to1_multi_solid_scope_and_scale_invariance(self) -> None:
        box1 = _make_box_solid("SolidA_", 30.0, 20.0, 10.0, origin=(0.0, 0.0, 0.0))
        box2 = _make_box_solid("SolidB_", 15.0, 15.0, 25.0, origin=(50.0, 0.0, 0.0))
        add_guide_line(bpy.context.scene, (0.0, 0.0, 0.0), (0.0, 50.0, 0.0), is_infinite=True)
        bpy.context.scene.isosketch.show_printer_volume = True

        with tempfile.TemporaryDirectory() as tmpdir:
            all_path = os.path.join(tmpdir, "multi.3mf")
            res_all = export_3mf_1to1(bpy.context, all_path, scope="ALL")
            self.assertEqual(res_all["object_count"], 2)
            parsed_all = parse_3mf_package(all_path)
            self.assertEqual(parsed_all["unit"], "millimeter")
            self.assertEqual(len(parsed_all["objects"]), 2)
            self.assertEqual(parsed_all["build_items"], ["1", "2"])
            self.assertAlmostEqual(parsed_all["objects"][0]["bbox_mm"][0], 30.0, delta=1e-3)
            self.assertAlmostEqual(parsed_all["objects"][0]["bbox_mm"][1], 20.0, delta=1e-3)
            self.assertAlmostEqual(parsed_all["objects"][0]["bbox_mm"][2], 10.0, delta=1e-3)
            self.assertAlmostEqual(parsed_all["objects"][1]["bbox_mm"][0], 15.0, delta=1e-3)
            self.assertAlmostEqual(parsed_all["objects"][1]["bbox_mm"][1], 15.0, delta=1e-3)
            self.assertAlmostEqual(parsed_all["objects"][1]["bbox_mm"][2], 25.0, delta=1e-3)

            # Scope SELECTED exports only the selected solid
            bpy.ops.object.select_all(action="DESELECT")
            box1.select_set(True)
            bpy.context.view_layer.objects.active = box1
            sel_path = os.path.join(tmpdir, "single.3mf")
            res_sel = export_3mf_1to1(bpy.context, sel_path, scope="SELECTED")
            self.assertEqual(res_sel["object_count"], 1)
            parsed_sel = parse_3mf_package(sel_path)
            self.assertEqual(len(parsed_sel["objects"]), 1)

            # Scale invariance when scene scale_length = 1.0 (meters)
            clear_scene()
            bpy.context.scene.unit_settings.scale_length = 1.0
            _make_box_solid("Meter3MF_", 0.03, 0.02, 0.01)
            meter_3mf = os.path.join(tmpdir, "meter.3mf")
            export_3mf_1to1(bpy.context, meter_3mf, scope="ALL")
            parsed_m = parse_3mf_package(meter_3mf)
            self.assertAlmostEqual(parsed_m["objects"][0]["bbox_mm"][0], 30.0, delta=1e-3)
            self.assertAlmostEqual(parsed_m["objects"][0]["bbox_mm"][1], 20.0, delta=1e-3)
            self.assertAlmostEqual(parsed_m["objects"][0]["bbox_mm"][2], 10.0, delta=1e-3)

    def test_end_to_end_mvp_enclosure_diagnose_and_export(self) -> None:
        # Marcos's PRD journey: 80x50x30 mm enclosure, 2.4 mm wall offset, -27.6 mm cavity,
        # side circular through-cut hole (r=4 mm, 32s), 1.0 mm base chamfer -> diagnose & export
        enclosure = create_new_solid(bpy.context, name_prefix="Enclosure_")
        bm = bmesh.new()
        plane_z0 = LocalPlane.world_xy(0.0)
        res_rect = create_rectangle_by_size(bm, (0.0, 0.0, 0.0), 80.0, 50.0, plane_z0)
        f_base = res_rect.created_faces[0]
        push_pull_face(bm, f_base, 30.0)

        bm.faces.ensure_lookup_table()
        top_face = max(bm.faces, key=lambda f: f.calc_center_median().z)
        res_off, _, _ = offset_face(bm, top_face, 2.4)
        self.assertGreater(len(res_off.inner_faces), 0)
        push_pull_face(bm, res_off.inner_faces[0], -27.6)

        # Side through-cut hole on y=0 front wall (wall thickness = 2.4 mm)
        bm.faces.ensure_lookup_table()
        front_faces = [
            f for f in bm.faces
            if f.normal.y < -0.95 and abs(f.calc_center_median().y) < 1e-3
        ]
        self.assertEqual(len(front_faces), 1)
        f_front = front_faces[0]
        plane_front = LocalPlane.from_bmesh_face(f_front)
        res_hole = create_circle(bm, (40.0, 0.0, 15.0), 4.0, 32, plane_front, obj=enclosure)
        self.assertGreater(len(res_hole.inner_faces), 0)
        hole_face = min(res_hole.inner_faces, key=lambda f: f.calc_area())
        pp_hole = push_pull_face(bm, hole_face, -10.0)
        self.assertTrue(pp_hole.did_through_cut)

        # 1.0 mm chamfer on top outer rim
        bm.faces.ensure_lookup_table()
        rim_face = max(
            [f for f in bm.faces if f.normal.z > 0.95],
            key=lambda f: f.calc_center_median().z,
        )
        bevel_face_perimeter(bm, rim_face, offset=1.0, segments=1, include_coplanar_region=True)

        bm.to_mesh(enclosure.data)
        bm.free()
        enclosure.data.update()

        bpy.ops.object.select_all(action="DESELECT")
        enclosure.select_set(True)
        bpy.context.view_layer.objects.active = enclosure

        bpy.ops.isosketch.run_diagnostics()
        props = bpy.context.scene.isosketch
        self.assertTrue(props.diag_is_watertight)
        self.assertEqual(props.diag_non_manifold_edges, 0)
        self.assertEqual(props.diag_boundary_edges, 0)
        self.assertEqual(props.diag_inverted_faces, 0)
        self.assertEqual(props.diag_thin_wall_faces, 0)

        with tempfile.TemporaryDirectory() as tmpdir:
            out_3mf = os.path.join(tmpdir, "enclosure.3mf")
            bpy.ops.isosketch.export_print3d(
                filepath=out_3mf,
                export_format="3MF",
                export_scope="SELECTED",
            )
            parsed = parse_3mf_package(out_3mf)
            bbox = parsed["objects"][0]["bbox_mm"]
            self.assertAlmostEqual(bbox[0], 80.0, delta=1e-3)
            self.assertAlmostEqual(bbox[1], 50.0, delta=1e-3)
            self.assertAlmostEqual(bbox[2], 30.0, delta=1e-3)

            out_stl = os.path.join(tmpdir, "enclosure.stl")
            bpy.ops.isosketch.export_print3d(
                filepath=out_stl,
                export_format="STL_BIN",
                export_scope="SELECTED",
            )
            clear_scene()
            bpy.ops.wm.stl_import(filepath=out_stl, global_scale=1.0, use_scene_unit=False)
            imp = bpy.context.selected_objects[0]
            dims_stl = _object_bbox_dims(imp)
            self.assertAlmostEqual(dims_stl[0], 80.0, delta=1e-3)
            self.assertAlmostEqual(dims_stl[1], 50.0, delta=1e-3)
            self.assertAlmostEqual(dims_stl[2], 30.0, delta=1e-3)
