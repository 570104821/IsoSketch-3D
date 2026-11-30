# SPDX-License-Identifier: GPL-3.0-or-later
"""WorkSpaceTool toolbar definitions for Object Mode and Edit Mesh Mode (RF-02, RF-05)."""

from __future__ import annotations

import bpy
from bpy.types import WorkSpaceTool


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


_TOOL_SPECS = (
    ("select", "IsoSelect", "SketchUp-style 1/2/3-click selection", "isosketch.select", "ops.generic.select"),
    ("draw_line", "IsoLine", "Draw coplanar lines/polylines with auto-split", "isosketch.draw_line", "ops.gpencil.primitive_line"),
    ("draw_rect", "IsoRect", "Draw coplanar rectangles (corner or centered)", "isosketch.draw_rect", "ops.gpencil.primitive_box"),
    ("draw_circle", "IsoCircle", "Draw coplanar circles/regular polygons", "isosketch.draw_circle", "ops.gpencil.primitive_circle"),
    ("offset", "IsoOffset", "Offset face contour inward/outward with clamping", "isosketch.offset", "ops.mesh.inset"),
    ("push_pull", "IsoPushPull", "Push-Pull faces with automatic Through-Cut", "isosketch.push_pull", "ops.mesh.extrude_region_move"),
    ("bevel", "IsoBevel", "Interactive 45-degree Chamfer and rounded Fillet", "isosketch.bevel", "ops.mesh.bevel"),
    ("tape_measure", "IsoTape", "Measure distances and create non-exportable guide lines", "isosketch.tape_measure", "ops.view3d.ruler"),
)

_REGISTERED_TOOLS: list[type[WorkSpaceTool]] = []


def _build_tool_classes() -> dict[str, list[type[WorkSpaceTool]]]:
    by_mode: dict[str, list[type[WorkSpaceTool]]] = {"OBJECT": [], "EDIT_MESH": []}
    for mode in ("OBJECT", "EDIT_MESH"):
        mode_tag = "Obj" if mode == "OBJECT" else "Edit"
        for slug, label, desc, op_id, icon in _TOOL_SPECS:
            cls_name = f"ISOSKETCH_WT_{mode_tag}_{slug}"
            tool_id = f"isosketch_3d.{slug}_{mode.lower()}"
            cls = _make_tool_class(cls_name, mode, tool_id, label, desc, op_id, icon)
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
