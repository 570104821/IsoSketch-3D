# SPDX-License-Identifier: GPL-3.0-or-later
"""Calibrated 1:1 millimeter STL export wrapper using Blender 4.5 C++ wm.stl_export (RF-07.4)."""

from __future__ import annotations

import os

from .diagnostics import scale_to_millimeters


def _is_exportable_mesh(obj, context) -> bool:
    if obj is None or getattr(obj, "type", None) != "MESH":
        return False
    if getattr(obj, "hide_viewport", False):
        return False
    try:
        if hasattr(obj, "visible_get") and not obj.visible_get(view_layer=context.view_layer):
            return False
    except Exception:
        pass
    if obj.get("isosketch_guide", False) or obj.get("isosketch_non_exportable", False):
        return False
    data = getattr(obj, "data", None)
    if data is None or len(getattr(data, "polygons", ())) == 0:
        return False
    return True


def collect_exportable_objects(context, scope: str = "SELECTED") -> list:
    """Return visible, non-guide Mesh objects with geometry for export (RF-07.4)."""
    mode = (scope or "SELECTED").upper()
    if mode == "ALL":
        candidates = list(context.scene.objects)
    else:
        candidates = list(getattr(context, "selected_objects", []))
        active = getattr(context, "active_object", None)
        if not candidates and active is not None:
            candidates = [active]

    seen: set[int] = set()
    result: list = []
    for obj in candidates:
        if id(obj) in seen:
            continue
        seen.add(id(obj))
        if _is_exportable_mesh(obj, context):
            result.append(obj)
    return result


def export_stl_1to1(
    context,
    filepath: str,
    scope: str = "SELECTED",
    ascii_format: bool = False,
) -> dict[str, object]:
    """Export exportable mesh objects to STL at exact 1:1 millimeter scale using wm.stl_export."""
    import bpy

    objects = collect_exportable_objects(context, scope=scope)
    if not objects:
        raise ValueError("No exportable solid mesh objects found for STL export")

    target_path = os.path.abspath(filepath)
    if not target_path.lower().endswith(".stl"):
        target_path = f"{target_path}.stl"
    parent = os.path.dirname(target_path)
    if parent:
        os.makedirs(parent, exist_ok=True)

    scale_to_mm = scale_to_millimeters(context.scene.unit_settings.scale_length)

    prev_mode = getattr(context, "mode", "OBJECT")
    prev_active = getattr(context, "active_object", None)
    prev_selected = list(getattr(context, "selected_objects", []))

    try:
        if prev_mode != "OBJECT":
            try:
                bpy.ops.object.mode_set(mode="OBJECT")
            except Exception:
                pass

        for obj in list(context.scene.objects):
            try:
                obj.select_set(False)
            except Exception:
                pass

        for obj in objects:
            obj.select_set(True)
        if getattr(context, "view_layer", None) is not None:
            context.view_layer.objects.active = objects[0]

        bpy.ops.wm.stl_export(
            filepath=target_path,
            export_selected_objects=True,
            apply_modifiers=True,
            ascii_format=bool(ascii_format),
            use_scene_unit=False,
            global_scale=float(scale_to_mm),
            forward_axis="Y",
            up_axis="Z",
        )
    finally:
        for obj in list(context.scene.objects):
            try:
                obj.select_set(obj in prev_selected)
            except Exception:
                pass
        if getattr(context, "view_layer", None) is not None and prev_active is not None:
            try:
                context.view_layer.objects.active = prev_active
            except Exception:
                pass
        if prev_mode == "EDIT_MESH" and prev_active is not None and prev_active.type == "MESH":
            try:
                bpy.ops.object.mode_set(mode="EDIT")
            except Exception:
                pass

    return {
        "filepath": target_path,
        "object_count": len(objects),
        "objects": [o.name for o in objects],
        "scale_to_mm": scale_to_mm,
        "ascii_format": bool(ascii_format),
    }
