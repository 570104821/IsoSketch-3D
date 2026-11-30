# SPDX-License-Identifier: GPL-3.0-or-later
"""Scene setup in millimeters, orthographic isometric views, printer volume, and clean workspace."""

from __future__ import annotations

import math

from ..constants import PRINTER_PRESETS, WORKSPACE_NAME

# Classic isometric tilt from +Z axis: acos(1 / sqrt(3)) ~= 54.73561 deg
# (equivalent to 35.26439 deg elevation above horizontal plane).
_ISO_TILT_RAD: float = math.acos(1.0 / math.sqrt(3.0))

VIEW_PRESET_EULERS_RAD: dict[str, tuple[float, float, float]] = {
    "ISO_NE": (_ISO_TILT_RAD, 0.0, math.radians(45.0)),
    "ISO_NW": (_ISO_TILT_RAD, 0.0, math.radians(135.0)),
    "ISO_SE": (_ISO_TILT_RAD, 0.0, math.radians(-45.0)),
    "ISO_SW": (_ISO_TILT_RAD, 0.0, math.radians(-135.0)),
    "TOP": (0.0, 0.0, 0.0),
    "FRONT": (math.pi * 0.5, 0.0, 0.0),
    "RIGHT": (math.pi * 0.5, 0.0, math.pi * 0.5),
}


def get_view_preset_euler_rad(preset: str) -> tuple[float, float, float]:
    """Return XYZ Euler angles (radians) for a named camera view preset."""
    key = (preset or "ISO_SE").upper()
    if key not in VIEW_PRESET_EULERS_RAD:
        raise ValueError(f"Unknown view preset: {preset}")
    return VIEW_PRESET_EULERS_RAD[key]


def _euler_xyz_to_quaternion_tuple(rx: float, ry: float, rz: float) -> tuple[float, float, float, float]:
    """Convert XYZ Euler angles (radians) to (w, x, y, z) quaternion without requiring bpy."""
    cx = math.cos(rx * 0.5)
    sx = math.sin(rx * 0.5)
    cy = math.cos(ry * 0.5)
    sy = math.sin(ry * 0.5)
    cz = math.cos(rz * 0.5)
    sz = math.sin(rz * 0.5)

    w = cx * cy * cz + sx * sy * sz
    x = sx * cy * cz - cx * sy * sz
    y = cx * sy * cz + sx * cy * sz
    z = cx * cy * sz - sx * sy * cz
    return (w, x, y, z)


def get_view_preset_quaternion(preset: str) -> tuple[float, float, float, float]:
    """Return (w, x, y, z) quaternion for a named view preset."""
    rx, ry, rz = get_view_preset_euler_rad(preset)
    return _euler_xyz_to_quaternion_tuple(rx, ry, rz)


def setup_millimeters_scene(context) -> dict[str, float | str | int]:
    """Configure the active scene and any 3D Viewports to 1:1 millimeters (RF-01.1)."""
    scene = context.scene
    unit = scene.unit_settings
    unit.system = "METRIC"
    unit.length_unit = "MILLIMETERS"
    unit.scale_length = 0.001

    updated_spaces = 0
    window_manager = getattr(context, "window_manager", None)
    if window_manager is not None:
        for window in window_manager.windows:
            screen = getattr(window, "screen", None)
            if screen is None:
                continue
            for area in screen.areas:
                if area.type != "VIEW_3D":
                    continue
                for space in area.spaces:
                    if space.type != "VIEW_3D":
                        continue
                    space.clip_start = 0.1
                    space.clip_end = 10000.0
                    overlay = getattr(space, "overlay", None)
                    if overlay is not None:
                        overlay.grid_scale = 1.0
                        overlay.grid_subdivisions = 10
                    updated_spaces += 1

    return {
        "system": unit.system,
        "length_unit": unit.length_unit,
        "scale_length": float(unit.scale_length),
        "updated_spaces": updated_spaces,
    }


def apply_view_preset(context, preset: str, frame_selected: bool = False) -> bool:
    """Switch the active 3D Viewport to an orthographic isometric or cardinal preset (RF-01.2)."""
    from mathutils import Quaternion

    quat_tuple = get_view_preset_quaternion(preset)
    quat = Quaternion(quat_tuple)

    target_space = getattr(context, "space_data", None)
    if target_space is None or getattr(target_space, "type", None) != "VIEW_3D":
        target_space = None
        wm = getattr(context, "window_manager", None)
        if wm is not None:
            for window in wm.windows:
                if window.screen is None:
                    continue
                for area in window.screen.areas:
                    if area.type == "VIEW_3D":
                        for space in area.spaces:
                            if space.type == "VIEW_3D":
                                target_space = space
                                break
                    if target_space is not None:
                        break
                if target_space is not None:
                    break

    if target_space is None or getattr(target_space, "region_3d", None) is None:
        return False

    r3d = target_space.region_3d
    r3d.view_perspective = "ORTHO"
    r3d.view_rotation = quat

    if frame_selected and getattr(context, "selected_objects", None):
        try:
            import bpy
            bpy.ops.view3d.view_selected(use_all_regions=False)
        except Exception:
            pass
    return True


def get_printer_volume_dimensions(scene) -> tuple[float, float, float]:
    """Return active printer build volume (X, Y, Z) in millimeters (RF-01.3)."""
    props = getattr(scene, "isosketch", None)
    if props is None:
        return (256.0, 256.0, 256.0)
    preset = getattr(props, "printer_preset", "BAMBU_256")
    entry = PRINTER_PRESETS.get(preset)
    if entry is not None and entry[1] is not None:
        return entry[1]
    return (
        max(1.0, float(getattr(props, "printer_custom_x", 220.0))),
        max(1.0, float(getattr(props, "printer_custom_y", 220.0))),
        max(1.0, float(getattr(props, "printer_custom_z", 250.0))),
    )


def create_clean_workspace(context) -> str:
    """Create or activate a focused IsoSketch workspace without mutating Layout."""
    import bpy

    existing = bpy.data.workspaces.get(WORKSPACE_NAME)
    if existing is None:
        src_ws = context.workspace
        if src_ws is not None:
            # Duplicate current workspace safely via copy() when supported or operator fallback
            try:
                bpy.ops.workspace.duplicate()
                new_ws = context.workspace
                if new_ws is not None and new_ws != src_ws:
                    new_ws.name = WORKSPACE_NAME
                    existing = new_ws
            except Exception:
                existing = None

    if existing is not None and getattr(context, "window", None) is not None:
        context.window.workspace = existing
        for area in existing.screens[0].areas:
            if area.type == "VIEW_3D":
                for space in area.spaces:
                    if space.type == "VIEW_3D":
                        space.show_region_toolbar = True
                        space.show_region_ui = True
                        if space.region_3d is not None:
                            space.region_3d.view_perspective = "ORTHO"
                break
        return existing.name

    return context.workspace.name if getattr(context, "workspace", None) else WORKSPACE_NAME
