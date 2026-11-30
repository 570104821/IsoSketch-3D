# SPDX-License-Identifier: GPL-3.0-or-later
"""Modal 2D outline operators, SketchUp smart selection, and tape-measure guides (RF-02, RF-04, RF-05)."""

from __future__ import annotations

import math
import time

import bmesh
import bpy
from bpy.types import Operator
from mathutils import Vector

from ..constants import (
    COLOR_GUIDE_LINE,
    DEFAULT_CIRCLE_SEGMENTS,
    EPSILON_DIST,
    MAX_CIRCLE_SEGMENTS,
    MIN_CIRCLE_SEGMENTS,
)
from ..core.inference import InferenceEngine, SnapResult
from ..core.solid_manager import (
    add_guide_line,
    commit_bmesh,
    ensure_target_solid,
    open_bmesh,
    smart_select_mesh,
)
from ..core.vcb import VCBController
from ..geometry.plane import LocalPlane, Vec3
from ..geometry.shapes_2d import (
    create_circle,
    create_polyline,
    create_rectangle,
    create_rectangle_by_size,
    generate_circle_points,
    generate_rectangle_points,
    offset_face,
)
from ..gpu_overlay import get_overlay_manager

_NAV_PASSTHROUGH_EVENTS = frozenset({
    "MIDDLEMOUSE",
    "TRACKPADPAN",
    "TRACKPADZOOM",
    "MOUSEROTATE",
    "MOUSESMARTZOOM",
    "NDOF_MOTION",
    "NDOF_BUTTON_MENU",
})


def _dist3(a: Vec3, b: Vec3) -> float:
    return math.sqrt((a[0] - b[0]) ** 2 + (a[1] - b[1]) ** 2 + (a[2] - b[2]) ** 2)


def _snapshot_object_mesh(obj) -> dict | None:
    """Capture a lightweight reversible snapshot of obj mesh data for post-confirm VCB resize."""
    if obj is None or obj.type != "MESH":
        return None
    bm, is_edit = open_bmesh(obj)
    snap_mesh = bpy.data.meshes.new(f"__isosketch_snap_{obj.name}")
    bm.to_mesh(snap_mesh)
    if not is_edit:
        bm.free()
    return {
        "object": obj,
        "mesh_backup": snap_mesh,
        "circles_backup": obj.get("isosketch_circles"),
    }


def _restore_object_mesh(snapshot: dict | None) -> None:
    """Restore obj mesh data from a snapshot without leaving orphaned mesh blocks."""
    if not snapshot:
        return
    obj = snapshot.get("object")
    snap_mesh = snapshot.get("mesh_backup")
    if obj is None or snap_mesh is None:
        return
    if obj.mode == "EDIT":
        bm = bmesh.from_edit_mesh(obj.data)
        bm.clear()
        bm.from_mesh(snap_mesh)
        bmesh.update_edit_mesh(obj.data, loop_triangles=True, destructive=True)
    else:
        bm = bmesh.new()
        bm.from_mesh(snap_mesh)
        bm.to_mesh(obj.data)
        bm.free()
        obj.data.update()

    circles_backup = snapshot.get("circles_backup")
    if circles_backup is None:
        if "isosketch_circles" in obj:
            del obj["isosketch_circles"]
    else:
        obj["isosketch_circles"] = circles_backup


def _discard_snapshot(snapshot: dict | None) -> None:
    if not snapshot:
        return
    snap_mesh = snapshot.get("mesh_backup")
    if snap_mesh is not None:
        try:
            bpy.data.meshes.remove(snap_mesh)
        except Exception:
            pass
        snapshot["mesh_backup"] = None


class IsoSketchModalBase(Operator):
    """Shared modal infrastructure: InferenceEngine, VCB, axis locks, GPU overlay cleanup, post-confirm edit."""

    bl_options = {"REGISTER", "UNDO"}

    def _init_modal_state(self, context, label: str, expect_pair: bool = False) -> None:
        self._engine = InferenceEngine()
        self._vcb = VCBController(label=label, expect_pair=expect_pair)
        self._last_snap: SnapResult | None = None
        self._mouse_xy: tuple[float, float] = (0.0, 0.0)
        self._post_confirm: bool = False
        self._commit_snapshot: dict | None = None
        self._commit_meta: dict = {}

        mgr = get_overlay_manager()
        mgr.ensure_registered()
        mgr.clear_modal_overlay()
        mgr.state.active = True
        mgr.state.vcb_text = self._vcb.format_display()
        mgr.tag_redraw_view3d(context)

    def _cleanup_modal(self, context) -> None:
        _discard_snapshot(getattr(self, "_commit_snapshot", None))
        self._commit_snapshot = None
        if hasattr(self, "_engine"):
            self._engine.clear_locks()
            self._engine.clear_hover()
        mgr = get_overlay_manager()
        mgr.clear_modal_overlay()
        mgr.tag_redraw_view3d(context)

    def _is_nav_event(self, event) -> bool:
        if event.type in _NAV_PASSTHROUGH_EVENTS:
            return True
        if event.type in ("WHEELUPMOUSE", "WHEELDOWNMOUSE") and not event.ctrl:
            return True
        return False

    def _handle_common_keys(self, context, event, anchor: Vec3 | None = None) -> str | None:
        """Handle arrow axis locks, Shift lock, and VCB keys. Returns action or None."""
        if event.type in ("LEFT_SHIFT", "RIGHT_SHIFT"):
            self._engine.set_shift_lock(
                event.value == "PRESS",
                current_result=self._last_snap,
                anchor_point=anchor,
            )
            return "SHIFT_UPDATE"

        if event.value == "PRESS" and event.type in ("RIGHT_ARROW", "LEFT_ARROW", "UP_ARROW", "DOWN_ARROW"):
            ref_dir = self._last_snap.hit_edge_dir if self._last_snap else None
            ref_norm = self._last_snap.normal if self._last_snap else None
            self._engine.update_axis_lock_key(event.type, ref_edge_dir=ref_dir, ref_face_normal=ref_norm)
            return "AXIS_UPDATE"

        if event.value == "PRESS":
            res = self._vcb.handle_event(event.type, event.unicode, event.value)
            if res != "IGNORED":
                return f"VCB_{res}"
        return None

    def _sync_overlay_snap(self, context, snap: SnapResult) -> None:
        mgr = get_overlay_manager()
        st = mgr.state
        st.active = True
        st.mouse_xy = self._mouse_xy
        st.snap_point_3d = snap.point
        st.snap_kind = snap.snap_type.value
        st.snap_color = snap.color
        st.tooltip_text = snap.label
        st.axis_lock_segment = snap.axis_line
        st.hover_guides = list(snap.guide_lines)
        st.vcb_text = self._vcb.format_display()
        st.vcb_error = self._vcb.state.last_error
        mgr.tag_redraw_view3d(context)


class ISOSKETCH_OT_select(Operator):
    """SketchUp-style 1/2/3-click smart selection (face, face+edges, linked shell)"""

    bl_idname = "isosketch.select"
    bl_label = "IsoSketch Select"
    bl_options = {"REGISTER", "UNDO"}

    _last_click_time: float = 0.0
    _last_hit_key: tuple | None = None
    _click_streak: int = 0

    def invoke(self, context, event):
        from bpy_extras.view3d_utils import region_2d_to_origin_3d, region_2d_to_vector_3d

        region = getattr(context, "region", None)
        rv3d = getattr(context, "region_data", None)
        if region is None or rv3d is None:
            return {"CANCELLED"}

        mouse_xy = (float(event.mouse_region_x), float(event.mouse_region_y))
        ray_origin = region_2d_to_origin_3d(region, rv3d, mouse_xy)
        ray_dir = region_2d_to_vector_3d(region, rv3d, mouse_xy)
        depsgraph = context.evaluated_depsgraph_get()

        engine = InferenceEngine()
        best_dist = float("inf")
        best_obj = None
        best_face = -1
        for obj in context.scene.objects:
            if obj.type != "MESH" or not obj.visible_get():
                continue
            entry = engine.bvh_cache.get_entry(obj, depsgraph=depsgraph)
            if entry is None:
                continue
            lo = entry.world_mat_inv @ ray_origin
            ld = (entry.world_mat_inv.to_3x3() @ ray_dir).normalized()
            hit_loc, _hit_norm, face_idx, _d = entry.bvh.ray_cast(lo, ld)
            if hit_loc is not None:
                w_dist = ((entry.world_mat @ hit_loc) - ray_origin).length
                if w_dist < best_dist:
                    best_dist = w_dist
                    best_obj = obj
                    best_face = int(face_idx)

        if best_obj is None:
            for o in list(context.selected_objects):
                o.select_set(False)
            ISOSKETCH_OT_select._click_streak = 0
            ISOSKETCH_OT_select._last_hit_key = None
            return {"FINISHED"}

        now = time.monotonic()
        hit_key = (best_obj.name, best_face)
        if hit_key == ISOSKETCH_OT_select._last_hit_key and (now - ISOSKETCH_OT_select._last_click_time) <= 0.45:
            ISOSKETCH_OT_select._click_streak = min(3, ISOSKETCH_OT_select._click_streak + 1)
        else:
            ISOSKETCH_OT_select._click_streak = 1
        ISOSKETCH_OT_select._last_click_time = now
        ISOSKETCH_OT_select._last_hit_key = hit_key

        for o in list(context.selected_objects):
            o.select_set(False)
        best_obj.select_set(True)
        context.view_layer.objects.active = best_obj

        smart_select_mesh(best_obj, click_count=ISOSKETCH_OT_select._click_streak, face_index=best_face)
        return {"FINISHED"}


class ISOSKETCH_OT_draw_line(IsoSketchModalBase):
    """Draw continuous 2D lines/polylines with coplanar auto-split and live VCB length"""

    bl_idname = "isosketch.draw_line"
    bl_label = "IsoSketch Line / Polyline"

    def invoke(self, context, event):
        if getattr(context, "area", None) is None or context.area.type != "VIEW_3D":
            return {"CANCELLED"}
        self._init_modal_state(context, label="Length", expect_pair=False)
        self._points: list[Vec3] = []
        self._plane: LocalPlane = LocalPlane.world_xy(0.0)
        self._target_obj = None
        self._last_click_time: float = 0.0
        self._mouse_xy = (float(event.mouse_region_x), float(event.mouse_region_y))
        self._update_query(context)
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def _update_query(self, context) -> None:
        anchor = self._points[-1] if self._points else None
        wp = self._plane if self._points else None
        snap = self._engine.query(context, self._mouse_xy, anchor_point=anchor, working_plane=wp)
        self._last_snap = snap

        mgr = get_overlay_manager()
        st = mgr.state
        st.preview_loop = list(self._points) + ([snap.point] if self._points else [])
        if self._points:
            d = _dist3(self._points[-1], snap.point)
            self._vcb.set_live_text(f"{d:.2f} mm")
        else:
            self._vcb.set_live_text("")
        self._sync_overlay_snap(context, snap)

    def _commit_chain(self, context, close_loop: bool = False) -> None:
        if len(self._points) < 2:
            return
        obj = ensure_target_solid(context, hit_obj=self._target_obj)
        mat_inv = obj.matrix_world.inverted_safe()
        local_pts = [tuple(mat_inv @ Vector(p)) for p in self._points]
        local_plane = LocalPlane.from_origin_and_normal(
            tuple(mat_inv @ Vector(self._plane.origin)),
            tuple((mat_inv.to_3x3() @ Vector(self._plane.normal)).normalized()),
            ref_axis=tuple((mat_inv.to_3x3() @ Vector(self._plane.u_axis)).normalized()),
        )
        bm, is_edit = open_bmesh(obj)
        create_polyline(bm, local_pts, local_plane, close_loop=close_loop)
        commit_bmesh(obj, bm, is_edit)
        self._engine.bvh_cache.invalidate(obj.name)

    def modal(self, context, event):
        if self._is_nav_event(event):
            return {"PASS_THROUGH"}

        self._mouse_xy = (float(event.mouse_region_x), float(event.mouse_region_y))

        if event.type == "MOUSEMOVE":
            self._update_query(context)
            return {"RUNNING_MODAL"}

        if event.type == "RIGHTMOUSE" and event.value == "PRESS":
            if len(self._points) >= 2:
                self._commit_chain(context, close_loop=False)
                self._cleanup_modal(context)
                return {"FINISHED"}
            self._cleanup_modal(context)
            return {"CANCELLED"}

        action = self._handle_common_keys(context, event, anchor=self._points[-1] if self._points else None)
        if action == "VCB_CANCEL_OP":
            self._cleanup_modal(context)
            return {"CANCELLED"}
        if action == "VCB_COMMIT":
            parsed = self._vcb.parse(expect_pair=False)
            if parsed.is_valid and parsed.kind == "scalar" and self._points and self._last_snap is not None:
                length = parsed.values[0]
                p0 = self._points[-1]
                dvec = Vector(self._last_snap.point) - Vector(p0)
                if dvec.length > 1e-6:
                    dvec.normalize()
                    p_next = tuple(Vector(p0) + dvec * length)
                    self._points.append(p_next)
                    self._vcb.clear_buffer()
                    self._engine.clear_locks()
                    if len(self._points) >= 3 and _dist3(p_next, self._points[0]) <= EPSILON_DIST * 10.0:
                        self._points[-1] = self._points[0]
                        self._commit_chain(context, close_loop=True)
                        self._cleanup_modal(context)
                        return {"FINISHED"}
            self._update_query(context)
            return {"RUNNING_MODAL"}
        if action is not None:
            self._update_query(context)
            return {"RUNNING_MODAL"}

        if event.type in ("RET", "NUMPAD_ENTER") and event.value == "PRESS" and not self._vcb.has_input:
            if len(self._points) >= 2:
                self._commit_chain(context, close_loop=False)
                self._cleanup_modal(context)
                return {"FINISHED"}

        if event.type == "LEFTMOUSE" and event.value == "PRESS":
            self._update_query(context)
            snap = self._last_snap
            if snap is None:
                return {"RUNNING_MODAL"}

            now = time.monotonic()
            is_double_click = (now - self._last_click_time) <= 0.35
            self._last_click_time = now

            if not self._points:
                self._points.append(snap.point)
                self._plane = snap.plane
                self._target_obj = snap.hit_object
                self._engine.clear_locks()
            else:
                if is_double_click and len(self._points) >= 2:
                    self._commit_chain(context, close_loop=False)
                    self._cleanup_modal(context)
                    return {"FINISHED"}

                # Close loop if clicking back on start point
                if len(self._points) >= 3 and _dist3(snap.point, self._points[0]) <= max(0.05, EPSILON_DIST):
                    self._points.append(self._points[0])
                    self._commit_chain(context, close_loop=True)
                    self._cleanup_modal(context)
                    return {"FINISHED"}

                if _dist3(snap.point, self._points[-1]) > EPSILON_DIST:
                    self._points.append(snap.point)
                    self._engine.clear_locks()
                    # Check if segment crossed/closed on an existing face -> commit segment immediately if chord
                    if self._target_obj is not None and len(self._points) >= 2:
                        pass
            self._update_query(context)
            return {"RUNNING_MODAL"}

        return {"RUNNING_MODAL"}


class ISOSKETCH_OT_draw_rect(IsoSketchModalBase):
    """Draw coplanar 2D rectangles (corner-to-corner or centered) with live VCB L,W"""

    bl_idname = "isosketch.draw_rect"
    bl_label = "IsoSketch Rectangle"

    def invoke(self, context, event):
        if getattr(context, "area", None) is None or context.area.type != "VIEW_3D":
            return {"CANCELLED"}
        self._init_modal_state(context, label="Dimensions", expect_pair=True)
        self._p1: Vec3 | None = None
        self._plane: LocalPlane = LocalPlane.world_xy(0.0)
        self._target_obj = None
        self._centered: bool = False
        self._lock_square: bool = False
        self._mouse_xy = (float(event.mouse_region_x), float(event.mouse_region_y))
        self._update_query(context)
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def _update_query(self, context) -> None:
        if self._post_confirm:
            mgr = get_overlay_manager()
            mgr.state.vcb_text = self._vcb.format_display()
            mgr.state.vcb_error = self._vcb.state.last_error
            mgr.tag_redraw_view3d(context)
            return

        wp = self._plane if self._p1 is not None else None
        snap = self._engine.query(context, self._mouse_xy, anchor_point=self._p1, working_plane=wp)
        self._last_snap = snap

        mgr = get_overlay_manager()
        st = mgr.state
        if self._p1 is not None:
            pts = generate_rectangle_points(
                self._plane, self._p1, snap.point, centered=self._centered, lock_square=self._lock_square
            )
            st.preview_loop = pts + [pts[0]]
            st.preview_fill_tris = [pts[0], pts[1], pts[2], pts[0], pts[2], pts[3]]
            u1, v1 = self._plane.to_2d(self._p1)
            u2, v2 = self._plane.to_2d(snap.point)
            w = abs(u2 - u1) * (2.0 if self._centered else 1.0)
            h = abs(v2 - v1) * (2.0 if self._centered else 1.0)
            if self._lock_square:
                s = max(w, h)
                w, h = s, s
            self._vcb.set_live_text(f"{w:.2f}, {h:.2f} mm")
        else:
            st.preview_loop = []
            st.preview_fill_tris = []
            self._vcb.set_live_text("")
        self._sync_overlay_snap(context, snap)

    def _commit_rect(self, context, p1: Vec3, width: float | None = None, height: float | None = None, p2: Vec3 | None = None, sign_u: float = 1.0, sign_v: float = 1.0) -> None:
        obj = ensure_target_solid(context, hit_obj=self._target_obj)
        self._target_obj = obj
        if self._commit_snapshot is None:
            self._commit_snapshot = _snapshot_object_mesh(obj)
        else:
            _restore_object_mesh(self._commit_snapshot)

        mat_inv = obj.matrix_world.inverted_safe()
        lp1 = tuple(mat_inv @ Vector(p1))
        local_plane = LocalPlane.from_origin_and_normal(
            tuple(mat_inv @ Vector(self._plane.origin)),
            tuple((mat_inv.to_3x3() @ Vector(self._plane.normal)).normalized()),
            ref_axis=tuple((mat_inv.to_3x3() @ Vector(self._plane.u_axis)).normalized()),
        )
        bm, is_edit = open_bmesh(obj)
        if width is not None and height is not None:
            create_rectangle_by_size(
                bm, lp1, width, height, local_plane, sign_u=sign_u, sign_v=sign_v, centered=self._centered
            )
        elif p2 is not None:
            lp2 = tuple(mat_inv @ Vector(p2))
            create_rectangle(bm, lp1, lp2, local_plane, centered=self._centered, lock_square=self._lock_square)
        commit_bmesh(obj, bm, is_edit)
        self._engine.bvh_cache.invalidate(obj.name)

    def modal(self, context, event):
        if self._is_nav_event(event):
            return {"PASS_THROUGH"}

        self._mouse_xy = (float(event.mouse_region_x), float(event.mouse_region_y))
        self._lock_square = bool(event.shift) and self._p1 is not None

        if event.type in ("LEFT_CTRL", "RIGHT_CTRL", "LEFT_ALT", "RIGHT_ALT") and event.value == "PRESS":
            if not self._post_confirm:
                self._centered = not self._centered
                self._update_query(context)
            return {"RUNNING_MODAL"}

        if event.type == "MOUSEMOVE":
            if not self._post_confirm:
                self._update_query(context)
            return {"RUNNING_MODAL"}

        if event.type == "RIGHTMOUSE" and event.value == "PRESS":
            self._cleanup_modal(context)
            return {"FINISHED"} if self._post_confirm else {"CANCELLED"}

        action = self._handle_common_keys(context, event, anchor=self._p1)
        if action == "VCB_CANCEL_OP":
            self._cleanup_modal(context)
            return {"FINISHED"} if self._post_confirm else {"CANCELLED"}

        if action == "VCB_COMMIT":
            parsed = self._vcb.parse(expect_pair=True)
            if parsed.is_valid and (self._p1 is not None or self._post_confirm):
                if parsed.kind == "pair":
                    w, h = parsed.values[0], parsed.values[1]
                elif parsed.kind == "scalar":
                    w = h = parsed.values[0]
                else:
                    self._update_query(context)
                    return {"RUNNING_MODAL"}

                p1 = self._commit_meta.get("p1", self._p1)
                su = self._commit_meta.get("su", 1.0)
                sv = self._commit_meta.get("sv", 1.0)
                if not self._post_confirm and self._last_snap is not None:
                    u1, v1 = self._plane.to_2d(p1)
                    u2, v2 = self._plane.to_2d(self._last_snap.point)
                    su = 1.0 if (u2 - u1) >= 0.0 else -1.0
                    sv = 1.0 if (v2 - v1) >= 0.0 else -1.0
                    self._commit_meta = {"p1": p1, "su": su, "sv": sv}

                self._commit_rect(context, p1, width=w, height=h, sign_u=su, sign_v=sv)
                self._vcb.clear_buffer()
                self._vcb.set_live_text(f"{abs(w):.2f}, {abs(h):.2f} mm")
                self._post_confirm = True
                get_overlay_manager().state.preview_loop = []
                get_overlay_manager().state.preview_fill_tris = []
                self._update_query(context)
                return {"RUNNING_MODAL"}
            self._update_query(context)
            return {"RUNNING_MODAL"}

        if action is not None:
            self._update_query(context)
            return {"RUNNING_MODAL"}

        if event.type == "LEFTMOUSE" and event.value == "PRESS":
            if self._post_confirm:
                # Start a fresh rectangle immediately
                _discard_snapshot(self._commit_snapshot)
                self._commit_snapshot = None
                self._post_confirm = False
                self._p1 = None
                self._vcb.clear_buffer()

            self._update_query(context)
            snap = self._last_snap
            if snap is None:
                return {"RUNNING_MODAL"}

            if self._p1 is None:
                self._p1 = snap.point
                self._plane = snap.plane
                self._target_obj = snap.hit_object
                self._engine.clear_locks()
            else:
                u1, v1 = self._plane.to_2d(self._p1)
                u2, v2 = self._plane.to_2d(snap.point)
                if abs(u2 - u1) > EPSILON_DIST and abs(v2 - v1) > EPSILON_DIST:
                    self._commit_meta = {
                        "p1": self._p1,
                        "su": 1.0 if (u2 - u1) >= 0.0 else -1.0,
                        "sv": 1.0 if (v2 - v1) >= 0.0 else -1.0,
                    }
                    self._commit_rect(context, self._p1, p2=snap.point)
                    self._post_confirm = True
                    self._p1 = None
                    get_overlay_manager().state.preview_loop = []
                    get_overlay_manager().state.preview_fill_tris = []
            self._update_query(context)
            return {"RUNNING_MODAL"}

        return {"RUNNING_MODAL"}


class ISOSKETCH_OT_draw_circle(IsoSketchModalBase):
    """Draw coplanar circles/regular polygons with configurable sides and live VCB radius/diameter"""

    bl_idname = "isosketch.draw_circle"
    bl_label = "IsoSketch Circle / Polygon"

    def invoke(self, context, event):
        if getattr(context, "area", None) is None or context.area.type != "VIEW_3D":
            return {"CANCELLED"}
        self._init_modal_state(context, label="Radius", expect_pair=False)
        props = getattr(context.scene, "isosketch", None)
        self._segments: int = int(getattr(props, "default_circle_segments", DEFAULT_CIRCLE_SEGMENTS))
        self._center: Vec3 | None = None
        self._plane: LocalPlane = LocalPlane.world_xy(0.0)
        self._target_obj = None
        self._diameter_mode: bool = False
        self._mouse_xy = (float(event.mouse_region_x), float(event.mouse_region_y))
        self._update_query(context)
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def _update_query(self, context) -> None:
        self._vcb.set_label("Diameter" if self._diameter_mode else "Radius")
        if self._post_confirm:
            mgr = get_overlay_manager()
            mgr.state.vcb_text = f"{self._vcb.format_display()} ({self._segments}s)"
            mgr.state.vcb_error = self._vcb.state.last_error
            mgr.tag_redraw_view3d(context)
            return

        wp = self._plane if self._center is not None else None
        snap = self._engine.query(context, self._mouse_xy, anchor_point=self._center, working_plane=wp)
        self._last_snap = snap

        mgr = get_overlay_manager()
        st = mgr.state
        if self._center is not None:
            r = _dist3(self._center, snap.point)
            if r > EPSILON_DIST:
                pts = generate_circle_points(self._plane, self._center, r, segments=self._segments)
                st.preview_loop = pts + [pts[0]]
                tris: list[Vec3] = []
                for i in range(1, len(pts) - 1):
                    tris.extend([pts[0], pts[i], pts[i + 1]])
                st.preview_fill_tris = tris
            else:
                st.preview_loop = []
                st.preview_fill_tris = []
            shown = r * (2.0 if self._diameter_mode else 1.0)
            self._vcb.set_live_text(f"{shown:.2f} mm | {self._segments}s")
        else:
            st.preview_loop = []
            st.preview_fill_tris = []
            self._vcb.set_live_text(f"{self._segments}s")
        self._sync_overlay_snap(context, snap)

    def _commit_circle(self, context, center: Vec3, radius: float) -> None:
        obj = ensure_target_solid(context, hit_obj=self._target_obj)
        self._target_obj = obj
        if self._commit_snapshot is None:
            self._commit_snapshot = _snapshot_object_mesh(obj)
        else:
            _restore_object_mesh(self._commit_snapshot)

        mat_inv = obj.matrix_world.inverted_safe()
        l_center = tuple(mat_inv @ Vector(center))
        local_plane = LocalPlane.from_origin_and_normal(
            tuple(mat_inv @ Vector(self._plane.origin)),
            tuple((mat_inv.to_3x3() @ Vector(self._plane.normal)).normalized()),
            ref_axis=tuple((mat_inv.to_3x3() @ Vector(self._plane.u_axis)).normalized()),
        )
        bm, is_edit = open_bmesh(obj)
        create_circle(
            bm,
            center=l_center,
            radius=radius,
            segments=self._segments,
            plane=local_plane,
            obj=obj,
            world_matrix=obj.matrix_world,
        )
        commit_bmesh(obj, bm, is_edit)
        self._engine.bvh_cache.invalidate(obj.name)

    def modal(self, context, event):
        if event.ctrl and event.type in ("WHEELUPMOUSE", "WHEELDOWNMOUSE") and event.value == "PRESS":
            delta = 1 if event.type == "WHEELUPMOUSE" else -1
            self._segments = max(MIN_CIRCLE_SEGMENTS, min(MAX_CIRCLE_SEGMENTS, self._segments + delta))
            if self._post_confirm and "radius" in self._commit_meta:
                self._commit_circle(context, self._commit_meta["center"], self._commit_meta["radius"])
            self._update_query(context)
            return {"RUNNING_MODAL"}

        if self._is_nav_event(event):
            return {"PASS_THROUGH"}

        self._mouse_xy = (float(event.mouse_region_x), float(event.mouse_region_y))

        if event.type in ("LEFT_CTRL", "RIGHT_CTRL", "LEFT_ALT", "RIGHT_ALT") and event.value == "PRESS":
            if not self._post_confirm:
                self._diameter_mode = not self._diameter_mode
                self._update_query(context)
            return {"RUNNING_MODAL"}

        if event.type == "MOUSEMOVE":
            if not self._post_confirm:
                self._update_query(context)
            return {"RUNNING_MODAL"}

        if event.type == "RIGHTMOUSE" and event.value == "PRESS":
            self._cleanup_modal(context)
            return {"FINISHED"} if self._post_confirm else {"CANCELLED"}

        action = self._handle_common_keys(context, event, anchor=self._center)
        if action == "VCB_CANCEL_OP":
            self._cleanup_modal(context)
            return {"FINISHED"} if self._post_confirm else {"CANCELLED"}

        if action == "VCB_COMMIT":
            parsed = self._vcb.parse(expect_pair=False)
            if parsed.is_valid:
                if parsed.kind == "segments" and parsed.segments is not None:
                    self._segments = parsed.segments
                    self._vcb.clear_buffer()
                    if self._post_confirm and "radius" in self._commit_meta:
                        self._commit_circle(context, self._commit_meta["center"], self._commit_meta["radius"])
                elif parsed.kind == "scalar" and (self._center is not None or self._post_confirm):
                    val = abs(parsed.values[0])
                    r = val * 0.5 if self._diameter_mode else val
                    if r > EPSILON_DIST:
                        c = self._commit_meta.get("center", self._center)
                        self._commit_meta = {"center": c, "radius": r}
                        self._commit_circle(context, c, r)
                        self._vcb.clear_buffer()
                        self._post_confirm = True
                        get_overlay_manager().state.preview_loop = []
                        get_overlay_manager().state.preview_fill_tris = []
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
                self._center = None
                self._vcb.clear_buffer()

            self._update_query(context)
            snap = self._last_snap
            if snap is None:
                return {"RUNNING_MODAL"}

            if self._center is None:
                self._center = snap.point
                self._plane = snap.plane
                self._target_obj = snap.hit_object
                self._engine.clear_locks()
            else:
                r = _dist3(self._center, snap.point)
                if r > EPSILON_DIST:
                    self._commit_meta = {"center": self._center, "radius": r}
                    self._commit_circle(context, self._center, r)
                    self._post_confirm = True
                    self._center = None
                    get_overlay_manager().state.preview_loop = []
                    get_overlay_manager().state.preview_fill_tris = []
            self._update_query(context)
            return {"RUNNING_MODAL"}

        return {"RUNNING_MODAL"}


class ISOSKETCH_OT_offset(IsoSketchModalBase):
    """Offset a face perimeter inward or outward with auto-split and clamping"""

    bl_idname = "isosketch.offset"
    bl_label = "IsoSketch Offset"

    def invoke(self, context, event):
        if getattr(context, "area", None) is None or context.area.type != "VIEW_3D":
            return {"CANCELLED"}
        self._init_modal_state(context, label="Offset", expect_pair=False)
        self._target_obj = None
        self._face_index: int = -1
        self._plane: LocalPlane = LocalPlane.world_xy(0.0)
        self._anchor: Vec3 | None = None
        self._last_click_time: float = 0.0
        self._mouse_xy = (float(event.mouse_region_x), float(event.mouse_region_y))
        self._update_query(context)
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def _compute_signed_offset(self, snap: SnapResult) -> float:
        if self._anchor is None:
            return 0.0
        u0, v0 = self._plane.to_2d(self._anchor)
        u1, v1 = self._plane.to_2d(snap.point)
        dist = math.hypot(u1 - u0, v1 - v0)
        # Positive if moving toward face center (inward), negative if moving away (outward)
        c2 = self._plane.to_2d(self._plane.origin)
        d_anchor = math.hypot(u0 - c2[0], v0 - c2[1])
        d_curr = math.hypot(u1 - c2[0], v1 - c2[1])
        return dist if d_curr <= d_anchor else -dist

    def _update_query(self, context) -> None:
        if self._post_confirm:
            mgr = get_overlay_manager()
            mgr.state.vcb_text = self._vcb.format_display()
            mgr.tag_redraw_view3d(context)
            return

        wp = self._plane if self._anchor is not None else None
        snap = self._engine.query(context, self._mouse_xy, anchor_point=self._anchor, working_plane=wp)
        self._last_snap = snap
        if self._anchor is not None:
            d = self._compute_signed_offset(snap)
            self._vcb.set_live_text(f"{d:.2f} mm")
        else:
            self._vcb.set_live_text("")
        self._sync_overlay_snap(context, snap)

    def _commit_offset(self, context, obj, face_idx: int, signed_dist: float) -> float:
        if obj is None or face_idx < 0:
            return 0.0
        self._target_obj = obj
        if self._commit_snapshot is None:
            self._commit_snapshot = _snapshot_object_mesh(obj)
        else:
            _restore_object_mesh(self._commit_snapshot)

        bm, is_edit = open_bmesh(obj)
        bm.faces.ensure_lookup_table()
        actual = 0.0
        if 0 <= face_idx < len(bm.faces):
            _res, actual, _clamped = offset_face(bm, bm.faces[face_idx], signed_dist)
        commit_bmesh(obj, bm, is_edit)
        self._engine.bvh_cache.invalidate(obj.name)
        if hasattr(context.scene, "isosketch") and abs(actual) > EPSILON_DIST:
            context.scene.isosketch.last_offset_distance = actual
        return actual

    def modal(self, context, event):
        if self._is_nav_event(event):
            return {"PASS_THROUGH"}

        self._mouse_xy = (float(event.mouse_region_x), float(event.mouse_region_y))

        if event.type == "MOUSEMOVE":
            if not self._post_confirm:
                self._update_query(context)
            return {"RUNNING_MODAL"}

        if event.type == "RIGHTMOUSE" and event.value == "PRESS":
            self._cleanup_modal(context)
            return {"FINISHED"} if self._post_confirm else {"CANCELLED"}

        action = self._handle_common_keys(context, event, anchor=self._anchor)
        if action == "VCB_CANCEL_OP":
            self._cleanup_modal(context)
            return {"FINISHED"} if self._post_confirm else {"CANCELLED"}

        if action == "VCB_COMMIT":
            parsed = self._vcb.parse(expect_pair=False)
            if parsed.is_valid and parsed.kind == "scalar" and (self._face_index >= 0 or self._post_confirm):
                obj = self._commit_meta.get("obj", self._target_obj)
                fidx = self._commit_meta.get("face_index", self._face_index)
                actual = self._commit_offset(context, obj, fidx, parsed.values[0])
                self._vcb.clear_buffer()
                self._vcb.set_live_text(f"{actual:.2f} mm")
                self._post_confirm = True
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
                self._anchor = None
                self._face_index = -1
                self._vcb.clear_buffer()

            self._update_query(context)
            snap = self._last_snap
            if snap is None:
                return {"RUNNING_MODAL"}

            now = time.monotonic()
            is_double_click = (now - self._last_click_time) <= 0.35
            self._last_click_time = now

            if self._anchor is None:
                if snap.hit_object is not None and snap.hit_face_index >= 0:
                    if is_double_click and hasattr(context.scene, "isosketch"):
                        last_d = float(context.scene.isosketch.last_offset_distance)
                        self._commit_meta = {"obj": snap.hit_object, "face_index": snap.hit_face_index}
                        self._commit_offset(context, snap.hit_object, snap.hit_face_index, last_d)
                        self._post_confirm = True
                    else:
                        self._target_obj = snap.hit_object
                        self._face_index = snap.hit_face_index
                        self._plane = snap.plane
                        self._anchor = snap.point
            else:
                signed_d = self._compute_signed_offset(snap)
                if abs(signed_d) > EPSILON_DIST:
                    self._commit_meta = {"obj": self._target_obj, "face_index": self._face_index}
                    self._commit_offset(context, self._target_obj, self._face_index, signed_d)
                    self._post_confirm = True
                    self._anchor = None
            self._update_query(context)
            return {"RUNNING_MODAL"}

        return {"RUNNING_MODAL"}


class ISOSKETCH_OT_tape_measure(IsoSketchModalBase):
    """Measure exact millimeter distances and create non-exportable guide lines (RF-05)"""

    bl_idname = "isosketch.tape_measure"
    bl_label = "IsoSketch Tape / Guides"

    def invoke(self, context, event):
        if getattr(context, "area", None) is None or context.area.type != "VIEW_3D":
            return {"CANCELLED"}
        self._init_modal_state(context, label="Distance", expect_pair=False)
        self._p1: Vec3 | None = None
        self._plane: LocalPlane = LocalPlane.world_xy(0.0)
        self._create_guide: bool = True
        self._mouse_xy = (float(event.mouse_region_x), float(event.mouse_region_y))
        self._update_query(context)
        context.window_manager.modal_handler_add(self)
        return {"RUNNING_MODAL"}

    def _update_query(self, context) -> None:
        wp = self._plane if self._p1 is not None else None
        snap = self._engine.query(context, self._mouse_xy, anchor_point=self._p1, working_plane=wp)
        self._last_snap = snap

        mgr = get_overlay_manager()
        st = mgr.state
        if self._p1 is not None:
            d = _dist3(self._p1, snap.point)
            mode_tag = "Guide" if self._create_guide else "Measure"
            self._vcb.set_label(mode_tag)
            self._vcb.set_live_text(f"{d:.2f} mm")
            st.hover_guides = [(self._p1, snap.point, COLOR_GUIDE_LINE)] + list(snap.guide_lines)
        else:
            st.hover_guides = list(snap.guide_lines)
            self._vcb.set_live_text("")
        self._sync_overlay_snap(context, snap)

    def modal(self, context, event):
        if self._is_nav_event(event):
            return {"PASS_THROUGH"}

        self._mouse_xy = (float(event.mouse_region_x), float(event.mouse_region_y))

        if event.type in ("LEFT_CTRL", "RIGHT_CTRL", "LEFT_ALT", "RIGHT_ALT") and event.value == "PRESS":
            self._create_guide = not self._create_guide
            self._update_query(context)
            return {"RUNNING_MODAL"}

        if event.type == "MOUSEMOVE":
            self._update_query(context)
            return {"RUNNING_MODAL"}

        if event.type == "RIGHTMOUSE" and event.value == "PRESS":
            self._cleanup_modal(context)
            return {"CANCELLED"}

        action = self._handle_common_keys(context, event, anchor=self._p1)
        if action == "VCB_CANCEL_OP":
            self._cleanup_modal(context)
            return {"CANCELLED"}

        if action == "VCB_COMMIT":
            parsed = self._vcb.parse(expect_pair=False)
            if parsed.is_valid and parsed.kind == "scalar" and self._p1 is not None and self._last_snap is not None:
                dist = parsed.values[0]
                dvec = Vector(self._last_snap.point) - Vector(self._p1)
                if dvec.length > 1e-6:
                    dvec.normalize()
                    p2 = tuple(Vector(self._p1) + dvec * dist)
                    if self._create_guide:
                        add_guide_line(context.scene, self._p1, p2, is_infinite=True)
                    else:
                        self.report({"INFO"}, f"Measured: {abs(dist):.3f} mm")
                    self._cleanup_modal(context)
                    return {"FINISHED"}
            self._update_query(context)
            return {"RUNNING_MODAL"}

        if action is not None:
            self._update_query(context)
            return {"RUNNING_MODAL"}

        if event.type == "LEFTMOUSE" and event.value == "PRESS":
            self._update_query(context)
            snap = self._last_snap
            if snap is None:
                return {"RUNNING_MODAL"}
            if self._p1 is None:
                self._p1 = snap.point
                self._plane = snap.plane
                self._engine.clear_locks()
            else:
                d = _dist3(self._p1, snap.point)
                if d > EPSILON_DIST:
                    if self._create_guide:
                        add_guide_line(context.scene, self._p1, snap.point, is_infinite=True)
                    else:
                        self.report({"INFO"}, f"Measured: {d:.3f} mm")
                    self._cleanup_modal(context)
                    return {"FINISHED"}
            self._update_query(context)
            return {"RUNNING_MODAL"}

        return {"RUNNING_MODAL"}


DRAW_2D_CLASSES = (
    ISOSKETCH_OT_select,
    ISOSKETCH_OT_draw_line,
    ISOSKETCH_OT_draw_rect,
    ISOSKETCH_OT_draw_circle,
    ISOSKETCH_OT_offset,
    ISOSKETCH_OT_tape_measure,
)
