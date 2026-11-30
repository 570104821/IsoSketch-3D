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
)
from bpy.types import AddonPreferences, PropertyGroup

from ..constants import (
    DEFAULT_BEVEL_SEGMENTS,
    DEFAULT_CIRCLE_SEGMENTS,
    DEFAULT_GRID_STEP_MM,
    HOVER_DELAY_SEC,
    MAX_BEVEL_SEGMENTS,
    MAX_CIRCLE_SEGMENTS,
    MIN_BEVEL_SEGMENTS,
    MIN_CIRCLE_SEGMENTS,
)

ROOT_PACKAGE = __name__.rsplit(".", 2)[0]


def _on_keymap_pref_update(self, _context) -> None:
    from .. import refresh_optional_keymaps
    refresh_optional_keymaps(bool(self.use_sketchup_keymap))


def _on_overlay_prop_update(_self, context) -> None:
    from ..gpu_overlay import get_overlay_manager
    get_overlay_manager().tag_redraw_view3d(context)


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
