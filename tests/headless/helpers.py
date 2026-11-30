# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared helpers for Blender headless tests."""

from __future__ import annotations

import bpy


def clear_scene() -> None:
    """Remove all objects, orphan meshes, and IsoSketch guides without unregistering add-on."""
    if getattr(bpy.context, "mode", "OBJECT") != "OBJECT":
        try:
            bpy.ops.object.mode_set(mode="OBJECT")
        except Exception:
            pass
    for obj in list(bpy.data.objects):
        bpy.data.objects.remove(obj, do_unlink=True)
    for mesh in list(bpy.data.meshes):
        bpy.data.meshes.remove(mesh, do_unlink=True)
    scene = bpy.context.scene
    if hasattr(scene, "isosketch"):
        scene.isosketch.guides.clear()
        scene.isosketch.auto_new_solid = False
        scene.isosketch.grid_snap_enabled = False
        scene.isosketch.grid_step_mm = 1.0
        scene.isosketch.default_circle_segments = 32
