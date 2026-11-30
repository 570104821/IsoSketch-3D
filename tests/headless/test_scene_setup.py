# SPDX-License-Identifier: GPL-3.0-or-later
"""Headless test: RF-01 scene setup in millimeters, cube dimensions, and printer volume."""

from __future__ import annotations

import unittest

import bmesh
import bpy

from isosketch_3d.core.scene_setup import get_printer_volume_dimensions
from isosketch_3d.gpu_overlay.print_volume import get_printer_volume_edges
from tests.headless.helpers import clear_scene


class TestSceneSetup(unittest.TestCase):
    def setUp(self) -> None:
        clear_scene()

    def test_setup_mm_and_cube_dimensions(self) -> None:
        res = bpy.ops.isosketch.setup_mm()
        self.assertEqual(res, {"FINISHED"})

        unit = bpy.context.scene.unit_settings
        self.assertEqual(unit.system, "METRIC")
        self.assertEqual(unit.length_unit, "MILLIMETERS")
        self.assertAlmostEqual(unit.scale_length, 0.001, places=9)

        # Create 20x20x20 mm cube (1 BU = 1 mm)
        mesh = bpy.data.meshes.new("Cube20")
        obj = bpy.data.objects.new("Cube20", mesh)
        bpy.context.scene.collection.objects.link(obj)
        bm = bmesh.new()
        bmesh.ops.create_cube(bm, size=20.0)
        bm.to_mesh(mesh)
        bm.free()
        mesh.update()

        self.assertAlmostEqual(obj.dimensions.x, 20.0, places=5)
        self.assertAlmostEqual(obj.dimensions.y, 20.0, places=5)
        self.assertAlmostEqual(obj.dimensions.z, 20.0, places=5)

    def test_printer_volume_presets_non_exportable(self) -> None:
        scene = bpy.context.scene
        before_objs = len(scene.objects)

        scene.isosketch.printer_preset = "A1_MINI"
        self.assertEqual(get_printer_volume_dimensions(scene), (180.0, 180.0, 180.0))

        scene.isosketch.printer_preset = "ENDER3"
        self.assertEqual(get_printer_volume_dimensions(scene), (220.0, 220.0, 250.0))

        scene.isosketch.printer_preset = "CUSTOM"
        scene.isosketch.printer_custom_x = 300.0
        scene.isosketch.printer_custom_y = 310.0
        scene.isosketch.printer_custom_z = 400.0
        self.assertEqual(get_printer_volume_dimensions(scene), (300.0, 310.0, 400.0))

        edges = get_printer_volume_edges((180.0, 180.0, 180.0), centered=True)
        self.assertEqual(len(edges), 24)
        self.assertEqual(len(scene.objects), before_objs)
