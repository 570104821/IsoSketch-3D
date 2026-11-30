# SPDX-License-Identifier: GPL-3.0-or-later
"""Scene properties and AddonPreferences for IsoSketch 3D."""

from __future__ import annotations

import bpy
from bpy.props import (
    BoolProperty,
    CollectionProperty,
    EnumProperty,
    FloatProperty,
    FloatVectorProperty,
    IntProperty,
    StringProperty,
)
from bpy.types import AddonPreferences, PropertyGroup

from ..constants import (
    DEFAULT_BEVEL_SEGMENTS,
    DEFAULT_CIRCLE_SEGMENTS,
    DEFAULT_GRID_STEP_MM,
    DEFAULT_MIN_WALL_MM,
    DEFAULT_OVERHANG_ANGLE_DEG,
    HOVER_DELAY_SEC,
    MAX_BEVEL_SEGMENTS,
    MAX_CIRCLE_SEGMENTS,
    MIN_BEVEL_SEGMENTS,
    MIN_CIRCLE_SEGMENTS,
)

ROOT_PACKAGE = __name__.rsplit(".", 2)[0]
_UPDATING_DIAG_PROPS = False


def _on_keymap_pref_update(self, _context) -> None:
    from .. import refresh_optional_keymaps
    refresh_optional_keymaps(bool(self.use_sketchup_keymap))


def _on_overlay_prop_update(_self, context) -> None:
    from ..gpu_overlay import get_overlay_manager
    get_overlay_manager().tag_redraw_view3d(context)


def _on_diag_prop_update(self, context) -> None:
    global _UPDATING_DIAG_PROPS
    if _UPDATING_DIAG_PROPS:
        return
    _UPDATING_DIAG_PROPS = True
    try:
        from ..gpu_overlay import get_overlay_manager
        from ..operators.op_print3d import refresh_scene_diagnostics

        if bool(getattr(self, "show_diagnostics_overlay", False)):
            refresh_scene_diagnostics(context)
        else:
            get_overlay_manager().clear_diagnostics_overlay()
            get_overlay_manager().tag_redraw_view3d(context)
    except Exception:
        pass
    finally:
        _UPDATING_DIAG_PROPS = False


class IsoSketchGuideItem(PropertyGroup):
    """Non-exportable tape-measure guide line stored on the scene."""

    p1: FloatVectorProperty(name="Start", size=3, default=(0.0, 0.0, 0.0))
    p2: FloatVectorProperty(name="End", size=3, default=(10.0, 0.0, 0.0))
    is_infinite: BoolProperty(name="Infinite Guide", default=True)


class IsoSketchSceneProps(PropertyGroup):
    """Scene-level settings for IsoSketch 3D."""

    printer_preset: EnumProperty(
        name="Preset",
        description="Printer build volume preset",
        items=[
            ("A1_MINI", "Bambu A1 Mini (180x180x180 mm)", "180 x 180 x 180 mm"),
            ("ENDER3", "Ender-3 (220x220x250 mm)", "220 x 220 x 250 mm"),
            ("BAMBU_256", "Bambu X1/P1/A1 (256x256x256 mm)", "256 x 256 x 256 mm"),
            ("CUSTOM", "Custom Dimensions", "Custom printer build volume"),
        ],
        default="BAMBU_256",
        update=_on_overlay_prop_update,
    )
    printer_custom_x: FloatProperty(
        name="Width X (mm)",
        default=220.0,
        min=10.0,
        max=2000.0,
        update=_on_overlay_prop_update,
    )
    printer_custom_y: FloatProperty(
        name="Depth Y (mm)",
        default=220.0,
        min=10.0,
        max=2000.0,
        update=_on_overlay_prop_update,
    )
    printer_custom_z: FloatProperty(
        name="Height Z (mm)",
        default=250.0,
        min=10.0,
        max=2000.0,
        update=_on_overlay_prop_update,
    )
    show_printer_volume: BoolProperty(
        name="Show Printer Volume",
        description="Display non-exportable printer build volume overlay",
        default=True,
        update=_on_overlay_prop_update,
    )
    printer_centered: BoolProperty(
        name="Center on Origin",
        description="Center XY build plate around world origin (0, 0, 0)",
        default=True,
        update=_on_overlay_prop_update,
    )

    auto_new_solid: BoolProperty(
        name="Auto-Isolate New Drawings",
        description="Force each new drawing operation to create an independent solid object",
        default=False,
    )
    grid_snap_enabled: BoolProperty(
        name="Grid Snap (mm)",
        description="Snap fallback points to millimeter grid steps on the active plane",
        default=False,
    )
    grid_step_mm: FloatProperty(
        name="Grid Step (mm)",
        default=DEFAULT_GRID_STEP_MM,
        min=0.05,
        max=100.0,
    )
    default_circle_segments: IntProperty(
        name="Circle Segments",
        default=DEFAULT_CIRCLE_SEGMENTS,
        min=MIN_CIRCLE_SEGMENTS,
        max=MAX_CIRCLE_SEGMENTS,
    )
    last_offset_distance: FloatProperty(
        name="Last Offset (mm)",
        default=2.0,
    )
    last_push_pull_distance: FloatProperty(
        name="Last Push-Pull (mm)",
        default=10.0,
    )
    last_bevel_offset: FloatProperty(
        name="Last Bevel Offset (mm)",
        default=1.0,
    )
    last_bevel_segments: IntProperty(
        name="Last Bevel Segments",
        default=DEFAULT_BEVEL_SEGMENTS,
        min=MIN_BEVEL_SEGMENTS,
        max=MAX_BEVEL_SEGMENTS,
    )
    guides: CollectionProperty(type=IsoSketchGuideItem)

    # 3D Print Diagnostics (RF-07.2 / RF-07.3)
    show_diagnostics_overlay: BoolProperty(
        name="Show Diagnostics Overlay",
        description="Highlight non-manifold edges, inverted normals, thin walls, and overhangs in viewport",
        default=False,
        update=_on_diag_prop_update,
    )
    diag_min_wall_mm: FloatProperty(
        name="Min Wall (mm)",
        description="Minimum printable wall thickness threshold in millimeters",
        default=DEFAULT_MIN_WALL_MM,
        min=0.1,
        max=20.0,
        update=_on_diag_prop_update,
    )
    diag_overhang_deg: FloatProperty(
        name="Overhang Angle (°)",
        description="Maximum unsupported overhang angle from vertical in degrees",
        default=DEFAULT_OVERHANG_ANGLE_DEG,
        min=5.0,
        max=89.0,
        update=_on_diag_prop_update,
    )
    diag_has_run: BoolProperty(name="Diagnostics Executed", default=False)
    diag_is_watertight: BoolProperty(name="Watertight", default=False)
    diag_target_name: StringProperty(name="Diagnosed Solid", default="")
    diag_non_manifold_edges: IntProperty(name="Non-Manifold Edges", default=0)
    diag_boundary_edges: IntProperty(name="Open Hole Edges", default=0)
    diag_inverted_faces: IntProperty(name="Inverted Faces", default=0)
    diag_thin_wall_faces: IntProperty(name="Thin Wall Faces", default=0)
    diag_overhang_faces: IntProperty(name="Overhang Faces", default=0)

    # 3D Print Export (RF-07.4)
    export_scope: EnumProperty(
        name="Scope",
        description="Which solid mesh objects to export",
        items=[
            ("SELECTED", "Selected Only", "Export selected solid objects"),
            ("ALL", "All Solids", "Export all visible solid objects in the scene"),
        ],
        default="SELECTED",
    )
    export_format: EnumProperty(
        name="Format",
        description="3D printing export file format calibrated 1:1 in millimeters",
        items=[
            ("3MF", "3MF (1:1 mm)", "Pure-Python 3MF archive in millimeters"),
            ("STL_BIN", "STL Binary (1:1 mm)", "Native C++ binary STL in millimeters"),
            ("STL_ASCII", "STL ASCII (1:1 mm)", "Native C++ ASCII STL in millimeters"),
        ],
        default="3MF",
    )


class IsoSketchPreferences(AddonPreferences):
    """User preferences for IsoSketch 3D."""

    bl_idname = ROOT_PACKAGE

    use_sketchup_keymap: BoolProperty(
        name="Use SketchUp Keymap (IsoSketch Tools)",
        description="Enable optional SketchUp single-key tool shortcuts (L, R, C, F, P, B, T, Space) in 3D View",
        default=False,
        update=_on_keymap_pref_update,
    )
    snap_radius_scale: FloatProperty(
        name="Snap Radius Scale",
        description="Multiplier for screen-space snap capture radii",
        default=1.0,
        min=0.5,
        max=2.5,
    )
    hover_delay_sec: FloatProperty(
        name="Hover Inference Delay (s)",
        description="Time to hover over a vertex or edge to pin an inference alignment",
        default=HOVER_DELAY_SEC,
        min=0.05,
        max=1.5,
    )
    default_circle_segments: IntProperty(
        name="Default Circle Segments",
        default=DEFAULT_CIRCLE_SEGMENTS,
        min=MIN_CIRCLE_SEGMENTS,
        max=MAX_CIRCLE_SEGMENTS,
    )

    def draw(self, context) -> None:
        layout = self.layout
        layout.prop(self, "use_sketchup_keymap")
        layout.prop(self, "snap_radius_scale")
        layout.prop(self, "hover_delay_sec")
        layout.prop(self, "default_circle_segments")


CLASSES = (
    IsoSketchGuideItem,
    IsoSketchSceneProps,
    IsoSketchPreferences,
)
