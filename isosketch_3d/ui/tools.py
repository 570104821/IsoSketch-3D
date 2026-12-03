# SPDX-License-Identifier: GPL-3.0-or-later
"""WorkSpaceTool toolbar definitions for Object Mode and Edit Mesh Mode (RF-02, RF-05)."""

from __future__ import annotations

import bpy
from bpy.props import StringProperty
from bpy.types import Operator, WorkSpaceTool

from ..core.scene_setup import is_isosketch_workspace
from .preferences import get_preferences


_TOOL_SPECS = (
    ("select", "Select", "Select an edge, face, or connected shell (Space)", "ops.generic.select", "SPACE"),
    ("draw_line", "Line", "Draw coplanar lines with auto-split (L)", "ops.gpencil.primitive_line", "L"),
    ("draw_rect", "Rectangle", "Draw a rectangle from a corner or center (R)", "ops.gpencil.primitive_box", "R"),
    ("draw_circle", "Circle", "Draw a circle or regular polygon (C)", "ops.gpencil.primitive_circle", "C"),
    ("offset", "Offset", "Offset the boundary of a face (F)", "ops.mesh.inset", "F"),
    ("push_pull", "Push-Pull", "Extrude or cut through a face (P)", "ops.mesh.extrude_region_move", "P"),
    ("bevel", "Bevel", "Chamfer or round edges (B)", "ops.mesh.bevel", "B"),
    ("tape_measure", "Tape Measure", "Measure distances or create guides (T)", "ops.view3d.ruler", "T"),
)
_TOOL_KEYS = {key: slug for slug, _, _, _, key in _TOOL_SPECS}
_CAMERA_KEYS = {("O", False): "rotate", ("H", False): "move", ("Z", False): "zoom", ("Z", True): "view_all"}
_ADDON_KEYMAPS = []


def active_tool_id(context):
    if context.workspace is None or context.mode not in {"OBJECT", "EDIT_MESH"}:
        return None
    tool = context.workspace.tools.from_space_view3d_mode(context.mode, create=False)
    return tool.idname if tool else None


def shortcuts_enabled(context):
    if not is_isosketch_workspace(context.workspace):
        return False
    prefs = get_preferences(context)
    return prefs is None or prefs.use_sketchup_keymap


def shortcut_action(event):
    if event.value != "PRESS" or event.ctrl or event.alt or event.oskey:
        return None, None
    camera = _CAMERA_KEYS.get((event.type, event.shift))
    tool = _TOOL_KEYS.get(event.type) if not event.shift else None
    return camera, tool


class ISOSKETCH_OT_activate_tool(Operator):
    bl_idname = "isosketch.activate_tool"
    bl_label = "Activate IsoSketch Tool"
    bl_options = {"INTERNAL"}

    tool: StringProperty()

    @classmethod
    def poll(cls, context):
        return (
            getattr(context.area, "type", None) == "VIEW_3D"
            and is_isosketch_workspace(context.workspace)
            and context.mode in {"OBJECT", "EDIT_MESH"}
        )

    def execute(self, context):
        if self.tool not in _TOOL_KEYS.values():
            return {"CANCELLED"}
        return bpy.ops.wm.tool_set_by_id(name=f"isosketch_3d.{self.tool}_{context.mode.lower()}")

    @classmethod
    def description(cls, context, properties):
        return next((desc for slug, _, desc, _, _ in _TOOL_SPECS if slug == properties.tool), "")


class ISOSKETCH_OT_workspace_shortcut(Operator):
    bl_idname = "isosketch.workspace_shortcut"
    bl_label = "IsoSketch Workspace Shortcut"
    bl_options = {"INTERNAL"}

    action: StringProperty()

    @classmethod
    def poll(cls, context):
        return (
            getattr(context.region, "type", None) == "WINDOW"
            and ISOSKETCH_OT_activate_tool.poll(context)
            and shortcuts_enabled(context)
        )

    def invoke(self, context, event):
        if self.action in _TOOL_KEYS.values():
            return bpy.ops.isosketch.activate_tool(tool=self.action)
        if self.action == "view_all":
            return bpy.ops.view3d.view_all("INVOKE_DEFAULT", center=False)
        if self.action in {"rotate", "move", "zoom"}:
            operator = getattr(bpy.ops.view3d, self.action)
            # The native modal owns subsequent events until click, Esc, or key release.
            operator("INVOKE_DEFAULT")
            return {"FINISHED"}
        return {"CANCELLED"}


def register_shortcuts():
    wm = bpy.context.window_manager
    keyconfig = wm.keyconfigs.addon if wm else None
    if keyconfig is None:
        return
    bindings = {(key, False): tool for key, tool in _TOOL_KEYS.items()} | _CAMERA_KEYS
    # The mode maps get first refusal for keys such as R (Rotate) and P
    # (Separate in Edit Mode). The operator poll falls through outside IsoSketch.
    for name in ("Object Mode", "Mesh"):
        keymap = keyconfig.keymaps.new(name=name)
        for (key, shift), action in bindings.items():
            item = keymap.keymap_items.new(
                ISOSKETCH_OT_workspace_shortcut.bl_idname, key, "PRESS", shift=shift, head=True
            )
            item.properties.action = action
            _ADDON_KEYMAPS.append((keymap, item))


def unregister_shortcuts():
    for keymap, item in reversed(_ADDON_KEYMAPS):
        try:
            keymap.keymap_items.remove(item)
        except (ReferenceError, RuntimeError):
            pass
    _ADDON_KEYMAPS.clear()


def draw_workspace_tools(layout, context):
    active = active_tool_id(context)
    row = layout.grid_flow(columns=2, even_columns=True, align=True)
    for slug, label, _, _, _ in _TOOL_SPECS:
        tool_id = f"isosketch_3d.{slug}_{context.mode.lower()}"
        row.operator(ISOSKETCH_OT_activate_tool.bl_idname, text=label, depress=active == tool_id).tool = slug


def _make_tool_class(
    cls_name: str,
    context_mode: str,
    idname: str,
    label: str,
    description: str,
    operator: str,
    icon: str,
):
    keymap = (
        (operator, {"type": "LEFTMOUSE", "value": "PRESS"}, {"properties": []}),
    )
    attrs = {
        "bl_space_type": "VIEW_3D",
        "bl_context_mode": context_mode,
        "bl_idname": idname,
        "bl_label": label,
        "bl_description": description,
        "bl_icon": icon,
        "bl_widget": None,
        "bl_keymap": keymap,
    }
    return type(cls_name, (WorkSpaceTool,), attrs)


_REGISTERED_TOOLS: list[type[WorkSpaceTool]] = []


def _build_tool_classes() -> dict[str, list[type[WorkSpaceTool]]]:
    by_mode: dict[str, list[type[WorkSpaceTool]]] = {"OBJECT": [], "EDIT_MESH": []}
    for mode in ("OBJECT", "EDIT_MESH"):
        mode_tag = "Obj" if mode == "OBJECT" else "Edit"
        for slug, label, desc, icon, _ in _TOOL_SPECS:
            cls_name = f"ISOSKETCH_WT_{mode_tag}_{slug}"
            tool_id = f"isosketch_3d.{slug}_{mode.lower()}"
            cls = _make_tool_class(cls_name, mode, tool_id, label, desc, f"isosketch.{slug}", icon)
            by_mode[mode].append(cls)
    return by_mode


def register_tools() -> list[type[WorkSpaceTool]]:
    """Register IsoSketch WorkSpaceTools for both OBJECT and EDIT_MESH modes."""
    unregister_tools()
    by_mode = _build_tool_classes()
    for mode, tools in by_mode.items():
        for idx, tool_cls in enumerate(tools):
            kwargs = {}
            if idx == 0:
                kwargs["separator"] = True
            else:
                kwargs["after"] = {tools[idx - 1].bl_idname}
            bpy.utils.register_tool(tool_cls, **kwargs)
            _REGISTERED_TOOLS.append(tool_cls)
    return list(_REGISTERED_TOOLS)


def unregister_tools() -> None:
    """Unregister all IsoSketch WorkSpaceTools cleanly."""
    for tool_cls in reversed(_REGISTERED_TOOLS):
        try:
            bpy.utils.unregister_tool(tool_cls)
        except Exception:
            pass
    _REGISTERED_TOOLS.clear()


TOOL_OPERATOR_CLASSES = (ISOSKETCH_OT_activate_tool, ISOSKETCH_OT_workspace_shortcut)
