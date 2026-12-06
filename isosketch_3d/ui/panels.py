# SPDX-License-Identifier: GPL-3.0-or-later
"""N-Panel UI for IsoSketch 3D in the 3D Viewport sidebar."""

from __future__ import annotations

from bpy.app.translations import pgettext_iface as iface_
from bpy.types import Panel

from ..core.scene_setup import is_isosketch_workspace, is_millimeter_scene
from .preferences import get_preferences
from .tools import draw_workspace_tools


class VIEW3D_PT_isosketch_main(Panel):
    """Main IsoSketch 3D sidebar panel in the 3D Viewport"""

    bl_label = "IsoSketch 3D"
    bl_idname = "VIEW3D_PT_isosketch_main"
    bl_space_type = "VIEW_3D"
    bl_region_type = "UI"
    bl_category = "IsoSketch 3D"

    def draw(self, context) -> None:
        layout = self.layout
        scene = context.scene
        props = getattr(scene, "isosketch", None)
        if props is None:
            return

        # Section 1: Scene & View (RF-01)
        box_scene = layout.box()
        box_scene.label(text="Scene & View", icon="SCENE_DATA")
        if is_isosketch_workspace(context.workspace):
            prefs = get_preferences(context)
            if prefs:
                box_scene.prop(prefs, "use_sketchup_keymap")
            if is_millimeter_scene(scene):
                draw_workspace_tools(box_scene, context)
            else:
                box_scene.label(text="Set up millimeters to start modeling.", icon="INFO")
        else:
            box_scene.operator("isosketch.create_workspace", icon="WORKSPACE")
        box_scene.operator("isosketch.new_mm_scene", icon="SCENE_DATA")
        box_scene.operator("isosketch.setup_mm", text="Setup Millimeters (1:1)", icon="DRIVER_DISTANCE")

        col_views = box_scene.column(align=True)
        col_views.label(text="Isometric Views")
        row_iso1 = col_views.row(align=True)
        for preset, lbl in (("ISO_NE", "Iso NE"), ("ISO_NW", "Iso NW")):
            op = row_iso1.operator("isosketch.set_view", text=lbl)
            op.preset = preset
        row_iso2 = col_views.row(align=True)
        for preset, lbl in (("ISO_SE", "Iso SE"), ("ISO_SW", "Iso SW")):
            op = row_iso2.operator("isosketch.set_view", text=lbl)
            op.preset = preset
        row_card = col_views.row(align=True)
        for preset, lbl in (("TOP", "Top (+Z)"), ("FRONT", "Front (-Y)"), ("RIGHT", "Right (+X)")):
            op = row_card.operator("isosketch.set_view", text=lbl)
            op.preset = preset

        box_printer = box_scene.box()
        box_printer.label(text="Printer Volume", icon="CUBE")
        box_printer.prop(props, "show_printer_volume")
        box_printer.prop(props, "printer_preset")
        if props.printer_preset == "CUSTOM":
            col_dim = box_printer.column(align=True)
            col_dim.prop(props, "printer_custom_x")
            col_dim.prop(props, "printer_custom_y")
            col_dim.prop(props, "printer_custom_z")
        box_printer.prop(props, "printer_centered")

        # Section 2: Modeling & Snap (RF-02, RF-03, RF-05)
        box_model = layout.box()
        box_model.label(text="Modeling & Snap", icon="SNAP_ON")
        box_model.operator("isosketch.new_solid", text="New Solid", icon="MESH_CUBE")
        box_model.prop(props, "auto_new_solid")
        box_model.prop(props, "grid_snap_enabled")
        if props.grid_snap_enabled:
            box_model.prop(props, "grid_step_mm")
        box_model.prop(props, "default_circle_segments")

        if not is_isosketch_workspace(context.workspace):
            row_tools3d = box_model.row(align=True)
            row_tools3d.operator("isosketch.push_pull", text="Push-Pull", icon="MOD_SOLIDIFY")
            row_tools3d.operator("isosketch.bevel", text="Bevel / Chamfer", icon="MOD_BEVEL")

        row_guides = box_model.row(align=True)
        row_guides.label(text=f"{iface_('Active Guides:')}{len(props.guides)}")
        row_guides.operator("isosketch.clear_guides", text="Clear Guides", icon="TRASH")

        # Section 3: 3D Print Diagnostics (RF-07.2, RF-07.3)
        box_diag = layout.box()
        box_diag.label(text="3D Print Diagnostics", icon="MOD_SOLIDIFY")
        if props.diag_has_run:
            if (
                props.diag_is_watertight
                and props.diag_thin_wall_faces == 0
                and props.diag_overhang_faces == 0
            ):
                box_diag.label(
                    text=iface_("{name}: Watertight (Manifold OK)").format(
                        name=props.diag_target_name
                    ),
                    icon="CHECKMARK",
                )
            else:
                col_stat = box_diag.column(align=True)
                col_stat.label(
                    text=iface_("Non-Manifold: {non_manifold} | Holes: {holes}").format(
                        non_manifold=props.diag_non_manifold_edges,
                        holes=props.diag_boundary_edges,
                    ),
                    icon="ERROR" if (props.diag_non_manifold_edges + props.diag_boundary_edges) > 0 else "INFO",
                )
                col_stat.label(
                    text=iface_("Inverted: {inverted} | Thin: {thin} | Overhang: {overhang}").format(
                        inverted=props.diag_inverted_faces,
                        thin=props.diag_thin_wall_faces,
                        overhang=props.diag_overhang_faces,
                    ),
                )
        else:
            box_diag.label(text="Manifold Guard active. Run check to inspect solid.")

        box_diag.prop(props, "show_diagnostics_overlay")
        row_thresh = box_diag.row(align=True)
        row_thresh.prop(props, "diag_min_wall_mm")
        row_thresh.prop(props, "diag_overhang_deg")
        row_diag_ops = box_diag.row(align=True)
        row_diag_ops.operator("isosketch.run_diagnostics", text="Run Diagnostics", icon="VIEWZOOM")
        row_diag_ops.operator("isosketch.auto_repair", text="Auto-Repair Mesh", icon="TOOL_SETTINGS")

        # Section 4: Export (RF-07.4)
        box_exp = layout.box()
        box_exp.label(text="Export (1:1 mm)", icon="EXPORT")
        box_exp.prop(props, "export_scope")
        box_exp.prop(props, "export_format")
        row_exp_btn = box_exp.row()
        row_exp_btn.scale_y = 1.4
        row_exp_btn.operator("isosketch.export_print3d", text="Export for 3D Printing", icon="FILE_3D")


PANEL_CLASSES = (VIEW3D_PT_isosketch_main,)
