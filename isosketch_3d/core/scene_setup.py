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


def is_millimeter_scene(scene) -> bool:
    unit = scene.unit_settings
    return (
        unit.system == "METRIC"
        and unit.length_unit == "MILLIMETERS"
        and math.isclose(unit.scale_length, 0.001, rel_tol=1e-6)
    )


def configure_millimeter_units(scene) -> None:
    unit = scene.unit_settings
    unit.system = "METRIC"
    unit.length_unit = "MILLIMETERS"
    unit.scale_length = 0.001


def _configure_millimeter_view(space) -> None:
    space.clip_start = 0.1
    space.clip_end = 10000.0
    space.overlay.grid_scale = 1.0
    space.overlay.grid_subdivisions = 10


def setup_millimeters_scene(context, *, current_view_only=False) -> dict[str, float | str | int]:
    """Configure the active scene and its modeling views to 1:1 millimeters."""
    configure_millimeter_units(context.scene)
    unit = context.scene.unit_settings
    updated_spaces = 0
    window_manager = getattr(context, "window_manager", None)
    if window_manager is not None:
        windows = (context.window,) if current_view_only else window_manager.windows
        for window in windows:
            screen = getattr(window, "screen", None)
            if screen is None:
                continue
            for area in screen.areas:
                if area.type != "VIEW_3D":
                    continue
                for space in area.spaces:
                    if space.type != "VIEW_3D":
                        continue
                    _configure_millimeter_view(space)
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


_WORKSPACE_MARKER = "isosketch_modeling_workspace"
_PENDING_SIDEBARS = {}


def is_isosketch_workspace(workspace) -> bool:
    return workspace is not None and bool(workspace.get(_WORKSPACE_MARKER))


def open_isosketch_workspace(context):
    """Configure the duplicate before Blender processes the workspace change."""
    import bpy

    existing = next((ws for ws in bpy.data.workspaces if is_isosketch_workspace(ws)), None)
    if existing is not None:
        context.window.workspace = existing
        _schedule_sidebar_focus(context.window, existing)
        return existing

    # v1.0 named its workspace IsoSketch, with no persistent marker.
    workspace = bpy.data.workspaces.get(WORKSPACE_NAME)
    if workspace is not None and not any(
        area.type == "VIEW_3D" for screen in workspace.screens for area in screen.areas
    ):
        workspace = None
    if workspace is None:
        before = set(bpy.data.workspaces)
        if "FINISHED" not in bpy.ops.workspace.duplicate():
            return None
        workspace = next((ws for ws in bpy.data.workspaces if ws not in before), None)
        if workspace is None:
            return None
        workspace.name = WORKSPACE_NAME

    workspace[_WORKSPACE_MARKER] = True
    workspace.use_pin_scene = False
    configure_workspace_views(workspace, context.scene)
    context.window.workspace = workspace
    _schedule_sidebar_focus(context.window, workspace)
    return workspace


def configure_workspace_views(workspace, scene) -> None:
    quaternion = get_view_preset_quaternion("ISO_SE")
    for screen in workspace.screens:
        for area in screen.areas:
            if area.type != "VIEW_3D":
                continue
            space = area.spaces.active
            space.show_region_toolbar = True
            space.show_region_ui = True
            region = space.region_3d
            region.view_perspective = "ORTHO"
            region.view_rotation = quaternion
            if not scene.objects:
                region.view_location = (0.0, 0.0, 0.0)
                region.view_distance = 150.0
            _configure_millimeter_view(space)


def _schedule_sidebar_focus(window, workspace):
    import bpy

    if bpy.app.background:
        return
    # Blender populates the sidebar's categories after the workspace is drawn.
    _PENDING_SIDEBARS[window.as_pointer()] = (workspace, 10)
    if not bpy.app.timers.is_registered(_focus_workspace_sidebar):
        bpy.app.timers.register(_focus_workspace_sidebar, first_interval=0.1)


def _focus_workspace_sidebar():
    import bpy

    windows = {window.as_pointer(): window for window in bpy.context.window_manager.windows}
    for pointer, (workspace, remaining) in list(_PENDING_SIDEBARS.items()):
        window = windows.get(pointer)
        if window is None or remaining == 0:
            del _PENDING_SIDEBARS[pointer]
            continue
        _PENDING_SIDEBARS[pointer] = (workspace, remaining - 1)
        if window.workspace != workspace:
            continue
        for area in window.screen.areas:
            if area.type != "VIEW_3D":
                continue
            sidebar = next((region for region in area.regions if region.type == "UI"), None)
            if sidebar is not None and not sidebar.is_property_readonly("active_panel_category"):
                sidebar.active_panel_category = "IsoSketch 3D"
                sidebar.tag_redraw()
                del _PENDING_SIDEBARS[pointer]
                break
    return 0.1 if _PENDING_SIDEBARS else None


def cancel_sidebar_focus():
    import bpy

    if bpy.app.timers.is_registered(_focus_workspace_sidebar):
        bpy.app.timers.unregister(_focus_workspace_sidebar)
    _PENDING_SIDEBARS.clear()
