# SPDX-License-Identifier: GPL-3.0-or-later
"""N-Panel UI for IsoSketch 3D in the 3D Viewport sidebar."""

from __future__ import annotations

from bpy.types import Panel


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
        box_scene.operator("isosketch.setup_mm", text="Setup Millimeters (1:1)", icon="DRIVER_DISTANCE")
        box_scene.operator("isosketch.create_workspace", text="Create Clean Workspace", icon="WORKSPACE")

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

        row_tools3d = box_model.row(align=True)
        row_tools3d.operator("isosketch.push_pull", text="Push-Pull", icon="MOD_SOLIDIFY")
        row_tools3d.operator("isosketch.bevel", text="Bevel / Chamfer", icon="MOD_BEVEL")

        row_guides = box_model.row(align=True)
        row_guides.label(text=f"Active Guides: {len(props.guides)}")
        row_guides.operator("isosketch.clear_guides", text="Clear Guides", icon="TRASH")

        # Section 3 & 4: Phase 3 roadmap previews
        box_diag = layout.box()
        box_diag.label(text="3D Print Diagnostics (Phase 3)", icon="MOD_SOLIDIFY")
        box_diag.label(text="Manifold Guard active. Overhang/Wall overlay in Phase 3.")

        box_exp = layout.box()
        box_exp.label(text="Export (Phase 3)", icon="EXPORT")
        box_exp.label(text="Coming in Phase 3: Diagnostics & STL/3MF Export")


PANEL_CLASSES = (VIEW3D_PT_isosketch_main,)
