# SPDX-License-Identifier: GPL-3.0-or-later
"""Scene setup, orthographic isometric views, solid isolation, and guide operators (RF-01, RF-02)."""

from __future__ import annotations

import bpy
from bpy.props import BoolProperty, EnumProperty
from bpy.types import Operator

from ..core.scene_setup import (
    apply_view_preset,
    configure_millimeter_units,
    configure_workspace_views,
    is_isosketch_workspace,
    open_isosketch_workspace,
    setup_millimeters_scene,
)
from ..core.solid_manager import clear_guides, create_new_solid
from ..gpu_overlay import get_overlay_manager


class ISOSKETCH_OT_setup_mm(Operator):
    """Configure scene units and viewport grid/clipping for 1:1 millimeter modeling"""

    bl_idname = "isosketch.setup_mm"
    bl_label = "Setup Millimeters (IsoSketch)"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        info = setup_millimeters_scene(
            context, current_view_only=is_isosketch_workspace(context.workspace)
        )
        get_overlay_manager().tag_redraw_view3d(context)
        self.report(
            {"INFO"},
            f"Scene set to 1:1 millimeters (scale_length={info['scale_length']:.3f})",
        )
        return {"FINISHED"}


class ISOSKETCH_OT_set_view(Operator):
    """Switch 3D Viewport to an orthographic isometric or cardinal view preset"""

    bl_idname = "isosketch.set_view"
    bl_label = "Set Isometric / Ortho View"
    bl_options = {"REGISTER"}

    preset: EnumProperty(
        name="View Preset",
        items=[
            ("ISO_NE", "Iso NE", "Isometric North-East"),
            ("ISO_NW", "Iso NW", "Isometric North-West"),
            ("ISO_SE", "Iso SE", "Isometric South-East"),
            ("ISO_SW", "Iso SW", "Isometric South-West"),
            ("TOP", "Top (+Z)", "Orthographic Top"),
            ("FRONT", "Front (-Y)", "Orthographic Front"),
            ("RIGHT", "Right (+X)", "Orthographic Right"),
        ],
        default="ISO_SE",
    )
    frame_selected: BoolProperty(name="Frame Selected", default=False)

    def execute(self, context):
        ok = apply_view_preset(context, self.preset, frame_selected=self.frame_selected)
        get_overlay_manager().tag_redraw_view3d(context)
        if not ok:
            self.report({"WARNING"}, "No active 3D Viewport region found")
        return {"FINISHED"}


class ISOSKETCH_OT_new_solid(Operator):
    """Create a new isolated solid mesh object ready for drawing"""

    bl_idname = "isosketch.new_solid"
    bl_label = "New Solid"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        if getattr(context, "mode", "OBJECT") != "OBJECT":
            try:
                bpy.ops.object.mode_set(mode="OBJECT")
            except Exception:
                pass
        obj = create_new_solid(context)
        self.report({"INFO"}, f"Created new solid: {obj.name}")
        return {"FINISHED"}


class ISOSKETCH_OT_clear_guides(Operator):
    """Remove all non-exportable tape-measure guide lines from the scene"""

    bl_idname = "isosketch.clear_guides"
    bl_label = "Clear All Guides"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        removed = clear_guides(context.scene)
        get_overlay_manager().tag_redraw_view3d(context)
        self.report({"INFO"}, f"Cleared {removed} guide(s)")
        return {"FINISHED"}


class ISOSKETCH_OT_create_workspace(Operator):
    """Open the IsoSketch modeling workspace for the current scene"""

    bl_idname = "isosketch.create_workspace"
    bl_label = "Open IsoSketch"
    bl_options = {"REGISTER"}

    @classmethod
    def poll(cls, context):
        return context.window is not None and getattr(context.area, "type", None) == "VIEW_3D"

    def execute(self, context):
        if open_isosketch_workspace(context) is None:
            self.report({"ERROR"}, "Could not open the IsoSketch workspace")
            return {"CANCELLED"}
        return {"FINISHED"}


class ISOSKETCH_OT_new_mm_scene(Operator):
    """Start an empty scene calibrated in millimeters"""

    bl_idname = "isosketch.new_mm_scene"
    bl_label = "New Millimeter Scene"
    bl_options = {"REGISTER", "UNDO"}

    @classmethod
    def poll(cls, context):
        return context.window is not None and getattr(context.area, "type", None) == "VIEW_3D"

    def execute(self, context):
        workspace = open_isosketch_workspace(context)
        if workspace is None:
            self.report({"ERROR"}, "Could not open the IsoSketch workspace")
            return {"CANCELLED"}

        scene = bpy.data.scenes.new("IsoSketch")
        configure_millimeter_units(scene)
        context.window.scene = scene
        configure_workspace_views(workspace, scene)
        return {"FINISHED"}


SCENE_CLASSES = (
    ISOSKETCH_OT_setup_mm,
    ISOSKETCH_OT_set_view,
    ISOSKETCH_OT_new_solid,
    ISOSKETCH_OT_clear_guides,
    ISOSKETCH_OT_create_workspace,
    ISOSKETCH_OT_new_mm_scene,
)
