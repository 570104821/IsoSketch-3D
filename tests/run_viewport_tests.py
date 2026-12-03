# SPDX-License-Identifier: GPL-3.0-or-later
"""Drive the first-part workflow with Blender's real viewport event handlers.

Run in a disposable Blender instance with --factory-startup
--enable-event-simulate --python tests/run_viewport_tests.py.
"""

import math
import os
from pathlib import Path
import sys
import tempfile
import traceback
import xml.etree.ElementTree as ET
import zipfile

import bpy
from bpy_extras.view3d_utils import location_3d_to_region_2d
from mathutils import Vector

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import isosketch_3d
from isosketch_3d.gpu_overlay import get_overlay_manager
from isosketch_3d.ui.preferences import get_preferences
from isosketch_3d.ui.tools import active_tool_id, shortcuts_enabled


def viewport():
    window = bpy.context.window_manager.windows[0]
    area = next(area for area in window.screen.areas if area.type == "VIEW_3D")
    region = next(region for region in area.regions if region.type == "WINDOW")
    return window, area, region


def viewport_context():
    window, area, region = viewport()
    return bpy.context.temp_override(window=window, area=area, region=region)


def event(key, value="PRESS", point=(0, 0, 0), **modifiers):
    window, area, region = viewport()
    xy = location_3d_to_region_2d(region, area.spaces.active.region_3d, Vector(point))
    assert xy is not None, point
    window.event_simulate(
        type=key, value=value, x=round(region.x + xy.x), y=round(region.y + xy.y), **modifiers
    )


def move(point):
    event("MOUSEMOVE", "NOTHING", point)


def key(name, **modifiers):
    event(name, **modifiers)
    event(name, "RELEASE", **modifiers)


def click(point):
    move(point)
    event("LEFTMOUSE", "PRESS", point)
    event("LEFTMOUSE", "RELEASE", point)


def measure(*keys):
    for name in keys:
        key(name)
    key("RET")


def require_tool(slug, mode="object"):
    with viewport_context():
        expected = f"isosketch_3d.{slug}_{mode}"
        assert active_tool_id(bpy.context) == expected, active_tool_id(bpy.context)


def require_dimensions(expected):
    scene = viewport()[0].scene
    assert len(scene.objects) == 1, list(scene.objects)
    obj = scene.objects[0]
    assert all(abs(actual - size) < 0.001 for actual, size in zip(obj.dimensions, expected)), obj.dimensions
    return obj


def test_first_part():
    window, area, _ = viewport()
    original_scene = window.scene
    original_workspace = window.workspace
    original_view = tuple(area.spaces.active.region_3d.view_rotation)
    with viewport_context():
        assert not shortcuts_enabled(bpy.context)
        assert bpy.ops.isosketch.create_workspace() == {"FINISHED"}
    yield

    window, area, _ = viewport()
    workspace = window.workspace
    assert workspace.name == "IsoSketch"
    assert window.scene == original_scene and "Cube" in original_scene.objects
    assert original_scene.unit_settings.scale_length == 1
    assert area.spaces.active.region_3d.view_perspective == "ORTHO"
    assert next(r for r in area.regions if r.type == "UI").active_panel_category == "IsoSketch 3D"
    assert tuple(next(a for a in original_workspace.screens[0].areas
                      if a.type == "VIEW_3D").spaces.active.region_3d.view_rotation) == original_view
    with viewport_context():
        assert shortcuts_enabled(bpy.context)
        prefs = get_preferences(bpy.context)
        assert prefs is not None
        prefs.use_sketchup_keymap = False
        assert not bpy.ops.isosketch.workspace_shortcut.poll()
        prefs.use_sketchup_keymap = True
        assert bpy.ops.isosketch.workspace_shortcut.poll()
        assert not bpy.ops.isosketch.draw_rect.poll()
        assert bpy.ops.isosketch.create_workspace() == {"FINISHED"}
        assert bpy.ops.isosketch.new_mm_scene() == {"FINISHED"}
    yield

    window, _, _ = viewport()
    assert window.workspace == workspace
    assert not window.scene.objects and "Cube" in original_scene.objects
    assert abs(window.scene.unit_settings.scale_length - 0.001) < 1e-8
    move((0, 0, 0))
    key("R")
    yield

    require_tool("draw_rect")
    click((0, 0, 0))
    yield

    overlay = get_overlay_manager()
    assert "opposite corner" in overlay.state.instruction
    key("FOUR")
    view = viewport()[1].spaces.active.region_3d
    before_orbit = view.view_rotation.copy()
    event("O")
    yield

    move((5, 6, 0))
    yield

    event("O", "RELEASE", (5, 6, 0))
    yield

    assert view.view_rotation.rotation_difference(before_orbit).angle > 0.01
    assert overlay.state.vcb_text.endswith(": 4"), overlay.state.vcb_text
    move((40, 30, 0))
    measure("ZERO", "SEMI_COLON", "THREE", "ZERO")
    yield

    require_dimensions((40, 30, 0))
    measure("ZERO", "SEMI_COLON", "TWO")
    yield

    require_dimensions((40, 30, 0))
    assert overlay.state.vcb_error == "Both dimensions must be nonzero"
    key("ESC")
    measure("FIVE", "ZERO", "SEMI_COLON", "THREE", "ZERO")
    yield

    require_dimensions((50, 30, 0))
    measure("FOUR", "ZERO", "SEMI_COLON", "THREE", "ZERO")
    key("P")
    yield

    require_tool("push_pull")
    obj = require_dimensions((40, 30, 0))
    center = sum((v.co for v in obj.data.vertices), Vector()) / len(obj.data.vertices)
    click(center)
    move(center + Vector((0, 0, 12)))
    measure("ONE", "FIVE")
    yield

    require_dimensions((40, 30, 15))
    key("Z", ctrl=True)
    yield

    require_dimensions((40, 30, 0))
    key("Z", ctrl=True, shift=True)
    yield

    require_dimensions((40, 30, 15))
    with viewport_context():
        assert bpy.ops.isosketch.activate_tool(tool="draw_circle") == {"FINISHED"}
    top = center + Vector((0, 0, 15))
    click(top)
    move(top + Vector((5, 0, 0)))
    measure("FIVE")
    key("P")
    yield

    require_tool("push_pull")
    click(top)
    move(top - Vector((0, 0, 10)))
    measure("MINUS", "ONE", "FIVE")
    key("SPACE")
    yield

    require_tool("select")
    obj = require_dimensions((40, 30, 15))
    with viewport_context(), tempfile.TemporaryDirectory() as directory:
        assert bpy.ops.isosketch.run_diagnostics() == {"FINISHED"}
        assert bpy.context.scene.isosketch.diag_is_watertight
        path = Path(directory) / "first-part.3mf"
        assert bpy.ops.isosketch.export_print3d(filepath=str(path)) == {"FINISHED"}
        with zipfile.ZipFile(path) as archive:
            model = ET.fromstring(archive.read("3D/3dmodel.model"))
        assert model.attrib["unit"] == "millimeter"
        vertices = model.findall(".//{*}vertex")
        for axis, expected in zip("xyz", (40, 30, 15)):
            values = [float(vertex.attrib[axis]) for vertex in vertices]
            assert abs(max(values) - min(values) - expected) <= 0.001
        from isosketch_3d.core.solid_manager import open_bmesh

        bm, _ = open_bmesh(obj)
        try:
            expected_volume = (40 * 30 - 16 * 25 * math.sin(math.tau / 32)) * 15
            assert abs(bm.calc_volume() - expected_volume) < 0.2, bm.calc_volume()
        finally:
            bm.free()

    lower_x = min(v.co.x for v in obj.data.vertices)
    near_edge = (lower_x, center.y, 15)
    click(near_edge)
    yield

    assert sum(edge.select for edge in obj.data.edges) == 1
    on_face = (lower_x + 8, center.y, 15)
    click(on_face)
    yield

    assert sum(face.select for face in obj.data.polygons) == 1
    click(on_face)
    yield

    assert sum(face.select for face in obj.data.polygons) == 1
    click(on_face)
    yield

    assert all(face.select for face in obj.data.polygons)
    with viewport_context():
        assert bpy.ops.object.mode_set(mode="EDIT") == {"FINISHED"}
    move(top)
    key("P")
    yield

    require_tool("push_pull", mode="edit_mesh")
    key("R")
    yield

    require_tool("draw_rect", mode="edit_mesh")
    with viewport_context():
        bpy.ops.object.mode_set(mode="OBJECT")
    window = viewport()[0]
    window.workspace = bpy.data.workspaces["Layout"]
    yield

    with viewport_context():
        assert not shortcuts_enabled(bpy.context)
    move((0, 0, 0))
    key("R")
    key("ESC")
    yield

    with viewport_context():
        assert not (active_tool_id(bpy.context) or "").startswith("isosketch_3d.")
        assert bpy.ops.isosketch.new_mm_scene() == {"FINISHED"}
    yield

    move((0, 0, 0))
    key("R")
    yield

    require_tool("draw_rect")
    click((0, 0, 0))
    move((10, 10, 0))
    measure("ONE", "ZERO", "SEMI_COLON", "ONE", "ZERO")
    yield

    require_dimensions((10, 10, 0))
    click((24, 0, 0))
    yield

    assert "opposite corner" in overlay.state.instruction
    move((30, 5, 0))
    measure("FIVE", "SEMI_COLON", "FIVE")
    yield

    obj = viewport()[0].scene.objects[0]
    assert len(obj.data.polygons) == 2
    key("Z", ctrl=True)
    yield

    obj = require_dimensions((10, 10, 0))
    assert len(obj.data.polygons) == 1
    assert bpy.ops.preferences.addon_disable(module="isosketch_3d") == {"FINISHED"}
    assert not overlay.is_registered
    for keymap in bpy.context.window_manager.keyconfigs.addon.keymaps:
        assert all(item.idname != "isosketch.workspace_shortcut" for item in keymap.keymap_items)


def advance():
    try:
        next(workflow)
        return 0.25
    except StopIteration:
        print("IsoSketch viewport workflow passed", flush=True)
        os._exit(0)
    except Exception:
        traceback.print_exc()
        sys.stderr.flush()
        os._exit(1)


if __name__ == "__main__":
    if bpy.app.background or bpy.data.filepath or "--enable-event-simulate" not in sys.argv:
        raise RuntimeError("Start a disposable GUI instance with --factory-startup and --enable-event-simulate")
    bpy.ops.preferences.addon_enable(module="isosketch_3d")
    workflow = test_first_part()
    bpy.app.timers.register(advance, first_interval=0.75)
