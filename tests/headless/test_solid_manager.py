# SPDX-License-Identifier: GPL-3.0-or-later
"""Headless test: RF-02 transparent solid management, New Solid isolation, and smart selection."""

from __future__ import annotations

import unittest

import bmesh
import bpy

from isosketch_3d.core.solid_manager import (
    commit_bmesh,
    ensure_target_solid,
    open_bmesh,
    smart_select_mesh,
)
from tests.headless.helpers import clear_scene


class TestSolidManager(unittest.TestCase):
    def setUp(self) -> None:
        clear_scene()
        bpy.ops.isosketch.setup_mm()

    def test_auto_solid_creation_and_new_solid_isolation(self) -> None:
        # Empty scene -> auto-creates IsoSolid_01
        s1 = ensure_target_solid(bpy.context)
        self.assertEqual(s1.name, "IsoSolid_01")
        self.assertEqual(s1.type, "MESH")

        # Subsequent call on active object reuses s1
        s1_again = ensure_target_solid(bpy.context)
        self.assertEqual(s1_again, s1)

        # New Solid operator creates an independent IsoSolid_02
        res = bpy.ops.isosketch.new_solid()
        self.assertEqual(res, {"FINISHED"})
        s2 = bpy.context.active_object
        self.assertEqual(s2.name, "IsoSolid_02")
        self.assertNotEqual(s1, s2)

    def test_edit_and_object_mode_bmesh_commit_and_smart_select(self) -> None:
        obj = ensure_target_solid(bpy.context)
        bm, is_edit = open_bmesh(obj)
        self.assertFalse(is_edit)
        bmesh.ops.create_cube(bm, size=20.0)
        commit_bmesh(obj, bm, is_edit)
        self.assertEqual(len(obj.data.polygons), 6)

        # Smart select: 1 click (1 face), 2 clicks (1 face + 4 edges), 3 clicks (6 faces / shell)
        bpy.ops.object.mode_set(mode="EDIT")
        s1 = smart_select_mesh(obj, click_count=1, face_index=0)
        self.assertEqual(s1["faces"], 1)

        s2 = smart_select_mesh(obj, click_count=2, face_index=0)
        self.assertEqual(s2["faces"], 1)
        self.assertEqual(s2["edges"], 4)
        self.assertEqual(s2["verts"], 4)

        s3 = smart_select_mesh(obj, click_count=3, face_index=0)
        self.assertEqual(s3["faces"], 6)
        self.assertEqual(s3["edges"], 12)
        self.assertEqual(s3["verts"], 8)
        bpy.ops.object.mode_set(mode="OBJECT")
