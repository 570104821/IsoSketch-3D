# SPDX-License-Identifier: GPL-3.0-or-later
"""Modal 3D modeling operators: smart Push-Pull (Through-Cut) and Chamfer/Fillet Bevel (RF-06)."""

from __future__ import annotations

import math

import bmesh
import bpy
from mathutils import Vector

from ..constants import (
    COLOR_BEVEL_EDGE,
    COLOR_LIMIT_WARNING,
    COLOR_PREVIEW_LINE,
    DEFAULT_BEVEL_SEGMENTS,
    DEFAULT_FILLET_SEGMENTS,
    EPSILON_DIST,
    MAX_BEVEL_SEGMENTS,
    MIN_BEVEL_SEGMENTS,
    THROUGH_CUT_TOL,
)
from ..core.inference import SnapResult, SnapType
from ..core.solid_manager import commit_bmesh, open_bmesh
from ..geometry.bevel_ops import bevel_edges, collect_face_bevel_edges, filter_bevelable_edges
from ..geometry.plane import LocalPlane, Vec3
from ..geometry.push_pull import PushPullLimit, analyze_push_pull_limits, project_ray_to_axis_line, push_pull_face
from ..gpu_overlay import get_overlay_manager
from .op_draw_2d import (
    IsoSketchModalBase,
    _discard_snapshot,
    _restore_object_mesh,
    _snapshot_object_mesh,
)


def _fan_tris(pts: list[Vec3]) -> list[Vec3]:
    if len(pts) < 3:
        return []
    tris: list[Vec3] = []
    for i in range(1, len(pts) - 1):
        tris.extend([pts[0], pts[i], pts[i + 1]])
    return tris


def _closest_mesh_edge_index(obj, hit_point_world: Vec3, face_index: int) -> int:
    """Return index of the closest 3D bevelable edge on face_index to hit_point_world."""
    bm, is_edit = open_bmesh(obj)
    try:
        bm.faces.ensure_lookup_table()
        if not (0 <= face_index < len(bm.faces)):
            return -1
        face = bm.faces[face_index]
        local_pt = obj.matrix_world.inverted_safe() @ Vector(hit_point_world)
        best_idx = -1
        best_d = float("inf")
        for edge in filter_bevelable_edges(list(face.edges)):
            a, b = edge.verts[0].co, edge.verts[1].co
            ab = b - a
            len_sq = ab.length_squared
            if len_sq <= 1e-12:
                continue
            t = max(0.0, min(1.0, (local_pt - a).dot(ab) / len_sq))
            proj = a + ab * t
            d = (local_pt - proj).length
            if d < best_d:
                best_d = d
                best_idx = edge.index
        return best_idx
    finally:
        if not is_edit:
            bm.free()


class ISOSKETCH_OT_push_pull(IsoSketchModalBase):
    """Extrude, recess, or cut through solid faces along their normal (RF-06.1)"""

    bl_idname = "isosketch.push_pull"
    start_instruction = "Click a face to push or pull."
    measure_instruction = "Click to set the depth or type a distance and press Enter."
    bl_label = "IsoSketch Push-Pull"

    def invoke(self, context, event):
        if getattr(context, "area", None) is None or context.area.type != "VIEW_3D":
            return {"CANCELLED"}
        self._init_modal_state(context, label="Distance", expect_pair=False)
        self._target_obj = None
        self._face_index: int = -1
        self._face_normal_world: Vector = Vector((0.0, 0.0, 1.0))
        self._face_origin_world: Vector = Vector((0.0, 0.0, 0.0))
        self._face_loop_world: list[Vec3] = []
        self._limit: PushPullLimit = PushPullLimit()
        self._new_section: bool = False
        self._current_dist: float = 0.0
        self._dragging: bool = False
        self._mouse_xy = (float(event.mouse_region_x), float(event.mouse_region_y))
        return self._start_modal(context, event)

    def _inspect_face(self, obj, face_idx: int) -> bool:
        if obj is None or obj.type != "MESH" or face_idx < 0:
            return False
        bm, is_edit = open_bmesh(obj)
        try:
            bm.faces.ensure_lookup_table()
            if not (0 <= face_idx < len(bm.faces)):
                return False
            face = bm.faces[face_idx]
            if not face.is_valid:
                return False
            face.normal_update()
            mw = obj.matrix_world
            n_mat = mw.to_3x3().inverted_safe().transposed()
            self._face_normal_world = (n_mat @ face.normal).normalized()
            self._face_origin_world = mw @ face.calc_center_median()
            self._face_loop_world = [
                tuple(mw @ v.co) for v in face.verts
            ]
            self._limit = analyze_push_pull_limits(bm, face)
            return True
        finally:
            if not is_edit:
                bm.free()

    def _compute_drag_distance(self, context, snap: SnapResult) -> float:
        from bpy_extras.view3d_utils import region_2d_to_origin_3d, region_2d_to_vector_3d

        # If inference snapped to a concrete geometric feature, project onto face normal
        if snap.snap_type in (
            SnapType.ENDPOINT,
            SnapType.INTERSECTION,
            SnapType.CIRCLE_CENTER,
            SnapType.MIDPOINT,
            SnapType.ON_EDGE,
            SnapType.ON_GUIDE,
        ):
            delta = Vector(snap.point) - self._face_origin_world
            return float(delta.dot(self._face_normal_world))

        region = getattr(context, "region", None)
        rv3d = getattr(context, "region_data", None)
        if region is not None and rv3d is not None:
            ro = region_2d_to_origin_3d(region, rv3d, self._mouse_xy)
            rd = region_2d_to_vector_3d(region, rv3d, self._mouse_xy)
            t = project_ray_to_axis_line(
                (float(ro.x), float(ro.y), float(ro.z)),
                (float(rd.x), float(rd.y), float(rd.z)),
                (float(self._face_origin_world.x), float(self._face_origin_world.y), float(self._face_origin_world.z)),
                (float(self._face_normal_world.x), float(self._face_normal_world.y), float(self._face_normal_world.z)),
            )
            if t is not None:
                return t

        delta = Vector(snap.point) - self._face_origin_world
        return float(delta.dot(self._face_normal_world))

    def _update_query(self, context) -> None:
        self._set_instruction(context, self._dragging)
        mgr = get_overlay_manager()
        st = mgr.state
        lbl = "Distance [New Section]" if self._new_section else "Distance"
        self._vcb.set_label(lbl)

        if self._post_confirm:
            st.vcb_text = self._vcb.format_display()
            st.vcb_error = self._vcb.state.last_error
            st.preview_loop = []
            st.preview_edges = []
            st.preview_fill_tris = []
            st.preview_color = None
            mgr.tag_redraw_view3d(context)
            return

        snap = self._engine.query(context, self._mouse_xy)
        self._last_snap = snap

        if not self._dragging:
            # Hover preview of target face under cursor
            st.preview_edges = []
            st.preview_color = None
            if snap.hit_object is not None and snap.hit_face_index >= 0:
                if self._inspect_face(snap.hit_object, snap.hit_face_index):
                    st.preview_loop = list(self._face_loop_world) + [self._face_loop_world[0]]
                    st.preview_fill_tris = _fan_tris(self._face_loop_world)
                else:
                    st.preview_loop = []
                    st.preview_fill_tris = []
            else:
                st.preview_loop = []
                st.preview_fill_tris = []
            self._vcb.set_live_text("")
            self._sync_overlay_snap(context, snap)
            return

        # Active push-pull drag preview
        raw_d = self._compute_drag_distance(context, snap)
        disp_d = raw_d
        at_limit = False
        limit_tag = ""

        if raw_d < 0.0 and self._limit.max_inward_depth is not None:
            depth = abs(raw_d)
            if self._limit.is_through_cut and self._limit.through_cut_depth is not None:
                if depth >= self._limit.through_cut_depth - THROUGH_CUT_TOL:
                    disp_d = -self._limit.through_cut_depth
                    at_limit = True
                    limit_tag = "Through Face"
            elif depth >= self._limit.max_inward_depth - EPSILON_DIST:
                disp_d = -self._limit.max_inward_depth
                at_limit = True
                limit_tag = "Limit / Through Face"

        self._current_dist = disp_d
        offset_vec = self._face_normal_world * disp_d
        moved_loop: list[Vec3] = [
            (p[0] + float(offset_vec.x), p[1] + float(offset_vec.y), p[2] + float(offset_vec.z))
            for p in self._face_loop_world
        ]
        if moved_loop:
            st.preview_loop = moved_loop + [moved_loop[0]]
            st.preview_fill_tris = _fan_tris(moved_loop)
            st.preview_edges = list(zip(self._face_loop_world, moved_loop))
        else:
            st.preview_loop = []
            st.preview_fill_tris = []
            st.preview_edges = []

        st.preview_color = COLOR_LIMIT_WARNING if at_limit else COLOR_PREVIEW_LINE
        self._vcb.set_live_text(f"{disp_d:.2f} mm")
        self._sync_overlay_snap(context, snap)
        if limit_tag:
            st.tooltip_text = limit_tag

    def _commit_push_pull(self, context, obj, face_idx: int, distance: float) -> PushPullLimit | None:
        if obj is None or obj.type != "MESH" or face_idx < 0:
            return None
        self._target_obj = obj
        if self._commit_snapshot is None:
            self._commit_snapshot = _snapshot_object_mesh(obj)
        else:
            _restore_object_mesh(self._commit_snapshot)

        bm, is_edit = open_bmesh(obj)
        bm.faces.ensure_lookup_table()
        actual = 0.0
        if 0 <= face_idx < len(bm.faces):
            res = push_pull_face(
                bm,
                bm.faces[face_idx],
                distance=distance,
                new_section=self._new_section,
                allow_through_cut=True,
                prevent_self_intersection=True,
                sanitize=True,
            )
            actual = res.actual_distance
        commit_bmesh(obj, bm, is_edit)
        self._engine.bvh_cache.invalidate(obj.name)

        if hasattr(context.scene, "isosketch") and abs(actual) > EPSILON_DIST:
            context.scene.isosketch.last_push_pull_distance = actual
        return actual

    def modal(self, context, event):
        boundary = self._before_modal_event(context, event)
        if boundary is not None:
            return boundary

        if self._is_nav_event(event):
            return {"PASS_THROUGH"}

        self._mouse_xy = (float(event.mouse_region_x), float(event.mouse_region_y))

        if event.type in ("LEFT_CTRL", "RIGHT_CTRL", "LEFT_ALT", "RIGHT_ALT") and event.value == "PRESS":
            if not self._post_confirm:
                self._new_section = not self._new_section
                self._update_query(context)
            return {"RUNNING_MODAL"}

        if event.type == "MOUSEMOVE":
            if not self._post_confirm:
                self._update_query(context)
            return {"RUNNING_MODAL"}

        if event.type == "RIGHTMOUSE" and event.value == "PRESS":
            self._cleanup_modal(context)
            return {"FINISHED"} if self._post_confirm else {"CANCELLED"}

        action = self._handle_common_keys(context, event, anchor=self._face_origin_world if self._dragging else None)
        if action == "VCB_CANCEL_OP":
            self._cleanup_modal(context)
            return {"FINISHED"} if self._post_confirm else {"CANCELLED"}

        if action == "VCB_COMMIT":
            parsed = self._vcb.parse(expect_pair=False)
            if parsed.is_valid and parsed.kind == "scalar" and (self._dragging or self._post_confirm):
                dist = float(parsed.values[0])
                if abs(dist) <= EPSILON_DIST:
                    self._vcb.state.last_error = "Enter a nonzero distance"
                    self._update_query(context)
                    return {"RUNNING_MODAL"}
                if not self._post_confirm and self._current_dist < -EPSILON_DIST and dist > 0.0:
                    # Keep inward direction if user dragged inward and typed positive magnitude
                    dist = -dist
                obj = self._commit_meta.get("obj", self._target_obj)
                fidx = self._commit_meta.get("face_index", self._face_index)
                self._commit_meta = {"obj": obj, "face_index": fidx}
                actual = self._commit_push_pull(context, obj, fidx, dist)
                self._vcb.clear_buffer()
                self._vcb.set_live_text(f"{(actual or 0.0):.2f} mm")
                self._post_confirm = True
                self._dragging = False
            self._update_query(context)
            return {"RUNNING_MODAL"}

        if action is not None:
            self._update_query(context)
            return {"RUNNING_MODAL"}

        if event.type == "LEFTMOUSE" and event.value == "PRESS":
            if self._post_confirm:
                _discard_snapshot(self._commit_snapshot)
                self._commit_snapshot = None
                self._post_confirm = False
                self._dragging = False
                self._face_index = -1
                self._vcb.clear_buffer()

            self._update_query(context)
            snap = self._last_snap
            if snap is None:
                return {"RUNNING_MODAL"}

            is_double_click = self._is_repeat_click((snap.hit_object, snap.hit_face_index))
            last_d = context.scene.isosketch.last_push_pull_distance

            if not self._dragging:
                if self._inspect_face(snap.hit_object, snap.hit_face_index):
                    self._target_obj = snap.hit_object
                    self._face_index = snap.hit_face_index
                    self._dragging = True
            elif is_double_click and abs(last_d) > EPSILON_DIST:
                self._commit_meta = {"obj": self._target_obj, "face_index": self._face_index}
                actual = self._commit_push_pull(context, self._target_obj, self._face_index, last_d)
                self._vcb.set_live_text(f"{actual:.2f} mm")
                self._post_confirm = abs(actual) > EPSILON_DIST
                self._dragging = not self._post_confirm
            else:
                if abs(self._current_dist) > EPSILON_DIST:
                    self._commit_meta = {"obj": self._target_obj, "face_index": self._face_index}
                    actual = self._commit_push_pull(context, self._target_obj, self._face_index, self._current_dist)
                    self._vcb.set_live_text(f"{(actual or 0.0):.2f} mm")
                    self._post_confirm = True
                    self._dragging = False
            self._update_query(context)
            return {"RUNNING_MODAL"}

        return {"RUNNING_MODAL"}


class ISOSKETCH_OT_bevel(IsoSketchModalBase):
    """Interactive 45-degree Chamfer and rounded Fillet Bevel for 3D printing (RF-06.2)"""

    bl_idname = "isosketch.bevel"
    start_instruction = "Click an edge or face to bevel."
    measure_instruction = "Click to set the bevel or type a width and press Enter."
    bl_label = "IsoSketch Bevel / Chamfer"

    def invoke(self, context, event):
        if getattr(context, "area", None) is None or context.area.type != "VIEW_3D":
            return {"CANCELLED"}
        self._init_modal_state(context, label="Chamfer 45°", expect_pair=False)
        self._vcb = VCBController_from_bevel()
        props = getattr(context.scene, "isosketch", None)
        saved_segs = int(getattr(props, "last_bevel_segments", DEFAULT_BEVEL_SEGMENTS)) if props else DEFAULT_BEVEL_SEGMENTS
        self._segments: int = max(MIN_BEVEL_SEGMENTS, min(MAX_BEVEL_SEGMENTS, saved_segs))
        self._fillet_segments: int = DEFAULT_FILLET_SEGMENTS if self._segments == 1 else self._segments
        self._target_obj = None
        self._edge_indices: list[int] = []
        self._edge_segments_world: list[tuple[Vec3, Vec3]] = []
        self._anchor_world: Vector = Vector((0.0, 0.0, 0.0))
        self._current_offset: float = 0.0
        self._dragging: bool = False
        self._mouse_xy = (float(event.mouse_region_x), float(event.mouse_region_y))
        return self._start_modal(context, event)

    def _is_nav_event(self, event) -> bool:
        if event.type in ("WHEELUPMOUSE", "WHEELDOWNMOUSE") and (self._dragging or self._post_confirm):
            return False
        return super()._is_nav_event(event)

    def _inspect_target_edges(self, obj, snap: SnapResult) -> bool:
        if obj is None or obj.type != "MESH" or snap.hit_face_index < 0:
            return False
        bm, is_edit = open_bmesh(obj)
        try:
            bm.faces.ensure_lookup_table()
            bm.edges.ensure_lookup_table()
            if not (0 <= snap.hit_face_index < len(bm.faces)):
                return False
            face = bm.faces[snap.hit_face_index]
            if not face.is_valid:
                return False

            mw = obj.matrix_world
            if snap.snap_type in (SnapType.ON_EDGE, SnapType.MIDPOINT):
                eidx = _closest_mesh_edge_index(obj, snap.point, snap.hit_face_index)
                if 0 <= eidx < len(bm.edges) and bm.edges[eidx].is_valid:
                    edges = filter_bevelable_edges([bm.edges[eidx]])
                else:
                    edges = collect_face_bevel_edges(face, include_coplanar_region=True)
            else:
                edges = collect_face_bevel_edges(face, include_coplanar_region=True)

            if not edges:
                return False
            self._edge_indices = [e.index for e in edges]
            self._edge_segments_world = [
                (tuple(mw @ e.verts[0].co), tuple(mw @ e.verts[1].co))
                for e in edges
            ]
            self._anchor_world = Vector(snap.point)
            return True
        finally:
            if not is_edit:
                bm.free()

    def _update_query(self, context) -> None:
        self._set_instruction(context, self._dragging)
        mode_lbl = "Chamfer 45°" if self._segments == 1 else "Fillet"
        self._vcb.set_label(mode_lbl)
        mgr = get_overlay_manager()
        st = mgr.state

        if self._post_confirm:
            st.vcb_text = f"{self._vcb.format_display()} | {self._segments}s"
            st.vcb_error = self._vcb.state.last_error
            st.preview_loop = []
            st.preview_edges = []
            st.preview_fill_tris = []
            mgr.tag_redraw_view3d(context)
            return

        snap = self._engine.query(context, self._mouse_xy)
        self._last_snap = snap

        if not self._dragging:
            st.preview_loop = []
            st.preview_fill_tris = []
            if snap.hit_object is not None and snap.hit_face_index >= 0 and self._inspect_target_edges(snap.hit_object, snap):
                st.preview_edges = list(self._edge_segments_world)
                st.preview_color = COLOR_BEVEL_EDGE
            else:
                st.preview_edges = []
                st.preview_color = None
            self._vcb.set_live_text(f"{self._segments}s")
            self._sync_overlay_snap(context, snap)
            return

        self._current_offset = float((Vector(snap.point) - self._anchor_world).length)
        st.preview_edges = list(self._edge_segments_world)
        st.preview_color = COLOR_BEVEL_EDGE
        self._vcb.set_live_text(f"{self._current_offset:.2f} mm | {self._segments}s")
        self._sync_overlay_snap(context, snap)

    def _commit_bevel(self, context, obj, edge_indices: list[int], offset: float, segments: int) -> float:
        if obj is None or obj.type != "MESH" or not edge_indices:
            return 0.0
        self._target_obj = obj
        if self._commit_snapshot is None:
            self._commit_snapshot = _snapshot_object_mesh(obj)
        else:
            _restore_object_mesh(self._commit_snapshot)

        bm, is_edit = open_bmesh(obj)
        bm.edges.ensure_lookup_table()
        edges = [bm.edges[i] for i in edge_indices if 0 <= i < len(bm.edges) and bm.edges[i].is_valid]
        actual = 0.0
        if edges:
            res = bevel_edges(bm, edges, offset=offset, segments=segments, clamp_overlap=True, sanitize=True)
            actual = res.actual_offset
        commit_bmesh(obj, bm, is_edit)
        self._engine.bvh_cache.invalidate(obj.name)

        if hasattr(context.scene, "isosketch") and actual > EPSILON_DIST:
            context.scene.isosketch.last_bevel_offset = actual
            context.scene.isosketch.last_bevel_segments = segments
        return actual

    def modal(self, context, event):
        boundary = self._before_modal_event(context, event)
        if boundary is not None:
            return boundary

        if (self._dragging or self._post_confirm) and event.type in ("WHEELUPMOUSE", "WHEELDOWNMOUSE") and event.value == "PRESS":
            delta = 1 if event.type == "WHEELUPMOUSE" else -1
            self._segments = max(MIN_BEVEL_SEGMENTS, min(MAX_BEVEL_SEGMENTS, self._segments + delta))
            if self._segments > 1:
                self._fillet_segments = self._segments
            if self._post_confirm and "offset" in self._commit_meta:
                actual = self._commit_bevel(
                    context,
                    self._commit_meta["obj"],
                    self._commit_meta["edges"],
                    self._commit_meta["offset"],
                    self._segments,
                )
                self._vcb.set_live_text(f"{actual:.2f} mm | {self._segments}s")
            self._update_query(context)
            return {"RUNNING_MODAL"}

        if self._is_nav_event(event):
            return {"PASS_THROUGH"}

        self._mouse_xy = (float(event.mouse_region_x), float(event.mouse_region_y))

        if event.type == "TAB" and event.value == "PRESS":
            if self._segments == 1:
                self._segments = max(2, self._fillet_segments)
            else:
                self._fillet_segments = self._segments
                self._segments = 1
            if self._post_confirm and "offset" in self._commit_meta:
                actual = self._commit_bevel(
                    context,
                    self._commit_meta["obj"],
                    self._commit_meta["edges"],
                    self._commit_meta["offset"],
                    self._segments,
                )
                self._vcb.set_live_text(f"{actual:.2f} mm | {self._segments}s")
            self._update_query(context)
            return {"RUNNING_MODAL"}

        if event.type == "MOUSEMOVE":
            if not self._post_confirm:
                self._update_query(context)
            return {"RUNNING_MODAL"}

        if event.type == "RIGHTMOUSE" and event.value == "PRESS":
            self._cleanup_modal(context)
            return {"FINISHED"} if self._post_confirm else {"CANCELLED"}

        action = self._handle_common_keys(context, event, anchor=self._anchor_world if self._dragging else None)
        if action == "VCB_CANCEL_OP":
            self._cleanup_modal(context)
            return {"FINISHED"} if self._post_confirm else {"CANCELLED"}

        if action == "VCB_COMMIT":
            parsed = self._vcb.parse(expect_pair=False)
            if parsed.is_valid:
                if parsed.kind == "segments" and parsed.segments is not None:
                    self._segments = parsed.segments
                    if self._segments > 1:
                        self._fillet_segments = self._segments
                    self._vcb.clear_buffer()
                    if self._post_confirm and "offset" in self._commit_meta:
                        actual = self._commit_bevel(
                            context,
                            self._commit_meta["obj"],
                            self._commit_meta["edges"],
                            self._commit_meta["offset"],
                            self._segments,
                        )
                        self._vcb.set_live_text(f"{actual:.2f} mm | {self._segments}s")
                elif parsed.kind == "scalar" and (self._dragging or self._post_confirm):
                    val = abs(float(parsed.values[0]))
                    if val > EPSILON_DIST:
                        obj = self._commit_meta.get("obj", self._target_obj)
                        edges = self._commit_meta.get("edges", self._edge_indices)
                        self._commit_meta = {"obj": obj, "edges": list(edges), "offset": val}
                        actual = self._commit_bevel(context, obj, edges, val, self._segments)
                        self._vcb.clear_buffer()
                        self._vcb.set_live_text(f"{actual:.2f} mm | {self._segments}s")
                        self._post_confirm = True
                        self._dragging = False
            self._update_query(context)
            return {"RUNNING_MODAL"}

        if action is not None:
            self._update_query(context)
            return {"RUNNING_MODAL"}

        if event.type == "LEFTMOUSE" and event.value == "PRESS":
            if self._post_confirm:
                _discard_snapshot(self._commit_snapshot)
                self._commit_snapshot = None
                self._post_confirm = False
                self._dragging = False
                self._edge_indices = []
                self._vcb.clear_buffer()

            self._update_query(context)
            snap = self._last_snap
            if snap is None:
                return {"RUNNING_MODAL"}

            if not self._dragging:
                if snap.hit_object is not None and snap.hit_face_index >= 0:
                    if self._inspect_target_edges(snap.hit_object, snap):
                        self._target_obj = snap.hit_object
                        self._dragging = True
            else:
                if self._current_offset > EPSILON_DIST and self._edge_indices:
                    self._commit_meta = {
                        "obj": self._target_obj,
                        "edges": list(self._edge_indices),
                        "offset": self._current_offset,
                    }
                    actual = self._commit_bevel(
                        context, self._target_obj, self._edge_indices, self._current_offset, self._segments
                    )
                    self._vcb.set_live_text(f"{actual:.2f} mm | {self._segments}s")
                    self._post_confirm = True
                    self._dragging = False
            self._update_query(context)
            return {"RUNNING_MODAL"}

        return {"RUNNING_MODAL"}


def VCBController_from_bevel():
    from ..core.vcb import VCBController

    return VCBController(
        label="Chamfer 45°",
        expect_pair=False,
        min_segments=MIN_BEVEL_SEGMENTS,
        max_segments=MAX_BEVEL_SEGMENTS,
    )


MODEL_3D_CLASSES = (
    ISOSKETCH_OT_push_pull,
    ISOSKETCH_OT_bevel,
)
