# SPDX-License-Identifier: GPL-3.0-or-later
"""3D print diagnostics, one-click auto-repair, and 1:1 STL/3MF export operators (RF-07)."""

from __future__ import annotations

import os

import bpy
from bpy.props import EnumProperty, StringProperty
from bpy.types import Operator

from ..constants import DEFAULT_MIN_WALL_MM, DEFAULT_OVERHANG_ANGLE_DEG
from ..core.solid_manager import commit_bmesh, open_bmesh
from ..geometry.manifold_guard import auto_repair_bmesh, check_manifold_status
from ..gpu_overlay import get_overlay_manager
from ..print3d import (
    DiagnosticsReport,
    analyze_object_diagnostics,
    collect_exportable_objects,
    export_3mf_1to1,
    export_stl_1to1,
)


def _resolve_target_mesh(context, obj=None):
    if obj is not None and getattr(obj, "type", None) == "MESH":
        return obj
    active = getattr(context, "active_object", None)
    if active is not None and getattr(active, "type", None) == "MESH":
        return active
    for sel in getattr(context, "selected_objects", []):
        if getattr(sel, "type", None) == "MESH":
            return sel
    return None


def refresh_scene_diagnostics(context, obj=None) -> DiagnosticsReport | None:
    """Run diagnostics on active/target mesh, update scene props and GPU overlay."""
    scene = getattr(context, "scene", None)
    props = getattr(scene, "isosketch", None) if scene is not None else None
    target = _resolve_target_mesh(context, obj=obj)
    mgr = get_overlay_manager()

    if scene is None or props is None or target is None:
        mgr.clear_diagnostics_overlay()
        if props is not None:
            props.diag_has_run = False
            props.diag_target_name = ""
            props.diag_is_watertight = False
            props.diag_non_manifold_edges = 0
            props.diag_boundary_edges = 0
            props.diag_inverted_faces = 0
            props.diag_thin_wall_faces = 0
            props.diag_overhang_faces = 0
        mgr.tag_redraw_view3d(context)
        return None

    min_wall = float(getattr(props, "diag_min_wall_mm", DEFAULT_MIN_WALL_MM))
    overhang_deg = float(getattr(props, "diag_overhang_deg", DEFAULT_OVERHANG_ANGLE_DEG))
    report = analyze_object_diagnostics(
        target,
        scene,
        min_wall_mm=min_wall,
        overhang_angle_deg=overhang_deg,
    )

    props.diag_has_run = True
    props.diag_target_name = report.object_name
    props.diag_is_watertight = report.is_watertight
    props.diag_non_manifold_edges = report.non_manifold_edges
    props.diag_boundary_edges = report.boundary_edges
    props.diag_inverted_faces = report.inverted_faces
    props.diag_thin_wall_faces = report.thin_wall_faces
    props.diag_overhang_faces = report.overhang_faces

    mgr.set_diagnostics_overlay(report)
    mgr.tag_redraw_view3d(context)
    return report


class ISOSKETCH_OT_run_diagnostics(Operator):
    """Analyze active mesh for non-manifold edges, inverted normals, thin walls, and overhangs"""

    bl_idname = "isosketch.run_diagnostics"
    bl_label = "Run 3D Print Diagnostics"
    bl_options = {"REGISTER"}

    def execute(self, context):
        target = _resolve_target_mesh(context)
        if target is None:
            self.report({"WARNING"}, "Select a Mesh object to run diagnostics")
            return {"CANCELLED"}

        report = refresh_scene_diagnostics(context, obj=target)
        if report is None:
            return {"CANCELLED"}

        if (
            report.is_watertight
            and report.thin_wall_faces == 0
            and report.overhang_faces == 0
        ):
            self.report({"INFO"}, f"{report.object_name}: Watertight (0 issues)")
        else:
            self.report(
                {"INFO"},
                (
                    f"{report.object_name}: "
                    f"non-manifold={report.non_manifold_edges}, "
                    f"holes={report.boundary_edges}, "
                    f"inverted={report.inverted_faces}, "
                    f"thin={report.thin_wall_faces}, "
                    f"overhangs={report.overhang_faces}"
                ),
            )
        return {"FINISHED"}


class ISOSKETCH_OT_auto_repair(Operator):
    """Merge doubles, purge loose/internal geometry, fill planar holes, and fix normals"""

    bl_idname = "isosketch.auto_repair"
    bl_label = "Auto-Repair Mesh"
    bl_options = {"REGISTER", "UNDO"}

    def execute(self, context):
        targets = [
            o for o in getattr(context, "selected_objects", [])
            if getattr(o, "type", None) == "MESH"
        ]
        if not targets:
            active = _resolve_target_mesh(context)
            if active is not None:
                targets = [active]
        if not targets:
            self.report({"WARNING"}, "Select a Mesh object to auto-repair")
            return {"CANCELLED"}

        total_before_issues = 0
        total_after_issues = 0
        total_filled = 0

        for obj in targets:
            bm, is_edit = open_bmesh(obj)
            res = auto_repair_bmesh(bm)
            commit_bmesh(obj, bm, is_edit)

            before = res["before"]
            after = res["after"]
            total_filled += int(res["filled_holes"])
            total_before_issues += (
                int(before["non_manifold_edges"])
                + int(before["boundary_edges"])
                + int(before["loose_edges"])
                + int(before["loose_verts"])
                + int(before["internal_faces"])
                + int(before["inverted_shells"])
            )
            total_after_issues += (
                int(after["non_manifold_edges"])
                + int(after["boundary_edges"])
                + int(after["loose_edges"])
                + int(after["loose_verts"])
                + int(after["internal_faces"])
                + int(after["inverted_shells"])
            )

        refresh_scene_diagnostics(context, obj=targets[0])
        self.report(
            {"INFO"},
            f"Auto-Repair complete: issues {total_before_issues} -> {total_after_issues}, filled holes={total_filled}",
        )
        return {"FINISHED"}


class ISOSKETCH_OT_export_print3d(Operator):
    """Export solids at calibrated 1:1 millimeter scale to 3MF or STL (RF-07.4)"""

    bl_idname = "isosketch.export_print3d"
    bl_label = "Export for 3D Printing"
    bl_options = {"REGISTER"}

    filepath: StringProperty(
        name="File Path",
        description="Destination file path for 3MF or STL export",
        subtype="FILE_PATH",
        default="",
    )
    filter_glob: StringProperty(
        default="*.3mf;*.stl",
        options={"HIDDEN"},
    )
    export_format: EnumProperty(
        name="Format",
        items=[
            ("3MF", "3MF (1:1 mm)", "Pure-Python 3MF archive in millimeters"),
            ("STL_BIN", "STL Binary (1:1 mm)", "Native C++ binary STL in millimeters"),
            ("STL_ASCII", "STL ASCII (1:1 mm)", "Native C++ ASCII STL in millimeters"),
        ],
        default="3MF",
    )
    export_scope: EnumProperty(
        name="Scope",
        items=[
            ("SELECTED", "Selected Only", "Export selected solid objects"),
            ("ALL", "All Solids", "Export all visible solid objects in the scene"),
        ],
        default="SELECTED",
    )

    def invoke(self, context, _event):
        props = getattr(context.scene, "isosketch", None)
        if props is not None:
            self.export_format = props.export_format
            self.export_scope = props.export_scope

        ext = ".3mf" if self.export_format == "3MF" else ".stl"
        self.filter_glob = f"*{ext}"

        if not self.filepath:
            target = _resolve_target_mesh(context)
            base_name = target.name if target is not None else "isosketch_model"
            blend_dir = os.path.dirname(bpy.data.filepath) if bpy.data.filepath else os.path.expanduser("~")
            self.filepath = os.path.join(blend_dir or os.path.expanduser("~"), f"{base_name}{ext}")

        context.window_manager.fileselect_add(self)
        return {"RUNNING_MODAL"}

    def execute(self, context):
        props = getattr(context.scene, "isosketch", None)
        fmt = (
            self.export_format
            if self.properties.is_property_set("export_format") or props is None
            else props.export_format
        )
        scope = (
            self.export_scope
            if self.properties.is_property_set("export_scope") or props is None
            else props.export_scope
        )

        if not self.filepath:
            self.report({"ERROR"}, "Specify a destination filepath for export")
            return {"CANCELLED"}

        targets = collect_exportable_objects(context, scope=scope)
        if not targets:
            self.report({"ERROR"}, "No exportable solid mesh objects found")
            return {"CANCELLED"}

        # Warn if any target solid is not watertight, while still allowing export
        non_watertight: list[str] = []
        for obj in targets:
            bm, is_edit = open_bmesh(obj)
            try:
                status = check_manifold_status(bm)
            finally:
                if not is_edit:
                    bm.free()
            if not status["is_watertight"]:
                non_watertight.append(obj.name)

        if fmt == "3MF":
            info = export_3mf_1to1(context, self.filepath, scope=scope)
        elif fmt == "STL_ASCII":
            info = export_stl_1to1(context, self.filepath, scope=scope, ascii_format=True)
        else:
            info = export_stl_1to1(context, self.filepath, scope=scope, ascii_format=False)

        if non_watertight:
            self.report(
                {"WARNING"},
                f"Exported {info['object_count']} solid(s) to {info['filepath']} (non-watertight: {', '.join(non_watertight)})",
            )
        else:
            self.report(
                {"INFO"},
                f"Exported {info['object_count']} solid(s) at 1:1 mm to {info['filepath']}",
            )
        return {"FINISHED"}


PRINT3D_CLASSES = (
    ISOSKETCH_OT_run_diagnostics,
    ISOSKETCH_OT_auto_repair,
    ISOSKETCH_OT_export_print3d,
)
