# SPDX-License-Identifier: GPL-3.0-or-later
"""Central SpaceView3D draw handler manager and shader helpers (Vulkan/Metal/OpenGL safe)."""

from __future__ import annotations

from dataclasses import dataclass, field


@dataclass
class OverlayState:
    """Mutable state drawn by modal operators on top of persistent overlays."""

    active: bool = False
    region_id: int | None = None
    preview_edges: list[tuple[tuple[float, float, float], tuple[float, float, float]]] = field(default_factory=list)
    preview_loop: list[tuple[float, float, float]] = field(default_factory=list)
    preview_fill_tris: list[tuple[float, float, float]] = field(default_factory=list)
    preview_color: tuple[float, float, float, float] | None = None
    axis_lock_segment: tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float, float]] | None = None
    hover_guides: list[tuple[tuple[float, float, float], tuple[float, float, float], tuple[float, float, float, float]]] = field(default_factory=list)
    snap_point_3d: tuple[float, float, float] | None = None
    snap_kind: str = ""
    snap_color: tuple[float, float, float, float] = (0.133, 0.773, 0.369, 1.0)
    tooltip_text: str = ""
    vcb_text: str = ""
    vcb_error: str = ""
    instruction: str = ""
    mouse_xy: tuple[float, float] = (0.0, 0.0)


@dataclass
class DiagnosticsOverlayData:
    """World-space buffers drawn when the 3D Print Diagnostics overlay is enabled."""

    object_name: str = ""
    non_manifold_edge_coords: list[tuple[float, float, float]] = field(default_factory=list)
    inverted_tris: list[tuple[float, float, float]] = field(default_factory=list)
    thin_wall_tris: list[tuple[float, float, float]] = field(default_factory=list)
    overhang_tris: list[tuple[float, float, float]] = field(default_factory=list)


def get_ui_scale(context) -> float:
    """Return HiDPI UI scale factor safely."""
    try:
        return max(1.0, float(context.preferences.system.ui_scale))
    except Exception:
        return 1.0


def draw_polyline_3d(
    coords: list[tuple[float, float, float]],
    color: tuple[float, float, float, float],
    line_width: float,
    region,
    ui_scale: float = 1.0,
    closed: bool = False,
    segments_mode: bool = False,
) -> None:
    """Draw 3D lines using POLYLINE_UNIFORM_COLOR (Vulkan/Metal/OpenGL portable)."""
    if len(coords) < 2 or region is None:
        return

    import gpu
    from gpu_extras.batch import batch_for_shader

    pts = list(coords)
    if closed and not segments_mode and len(pts) >= 3:
        pts.append(pts[0])

    mode = "LINES" if segments_mode else "LINE_STRIP"
    shader = gpu.shader.from_builtin("POLYLINE_UNIFORM_COLOR")
    batch = batch_for_shader(shader, mode, {"pos": pts})

    gpu.state.blend_set("ALPHA")
    try:
        shader.bind()
        shader.uniform_float("viewportSize", (float(region.width), float(region.height)))
        shader.uniform_float("lineWidth", float(max(1.0, line_width * ui_scale)))
        shader.uniform_float("color", color)
        batch.draw(shader)
    finally:
        gpu.state.blend_set("NONE")


def draw_polyline_2d(
    coords: list[tuple[float, float]],
    color: tuple[float, float, float, float],
    line_width: float,
    region,
    ui_scale: float = 1.0,
    closed: bool = False,
    segments_mode: bool = False,
) -> None:
    """Draw 2D screen-space lines using POLYLINE_UNIFORM_COLOR."""
    if len(coords) < 2 or region is None:
        return
    pts_3d = [(float(x), float(y), 0.0) for (x, y) in coords]
    draw_polyline_3d(
        pts_3d,
        color=color,
        line_width=line_width,
        region=region,
        ui_scale=ui_scale,
        closed=closed,
        segments_mode=segments_mode,
    )


def draw_dashed_lines_3d(
    segments: list[tuple[tuple[float, float, float], tuple[float, float, float]]],
    color: tuple[float, float, float, float],
    line_width: float,
    region,
    ui_scale: float = 1.0,
    dash_count: int = 12,
) -> None:
    """Subdivide 3D line segments into visible dashes using POLYLINE_UNIFORM_COLOR."""
    if not segments or region is None:
        return
    dashed_coords: list[tuple[float, float, float]] = []
    steps = max(2, dash_count * 2)
    for p0, p1 in segments:
        dx = p1[0] - p0[0]
        dy = p1[1] - p0[1]
        dz = p1[2] - p0[2]
        for i in range(0, steps, 2):
            t0 = i / steps
            t1 = min(1.0, (i + 1) / steps)
            dashed_coords.append((p0[0] + dx * t0, p0[1] + dy * t0, p0[2] + dz * t0))
            dashed_coords.append((p0[0] + dx * t1, p0[1] + dy * t1, p0[2] + dz * t1))
    if dashed_coords:
        draw_polyline_3d(
            dashed_coords,
            color=color,
            line_width=line_width,
            region=region,
            ui_scale=ui_scale,
            segments_mode=True,
        )


def draw_tris_3d(
    verts: list[tuple[float, float, float]],
    color: tuple[float, float, float, float],
) -> None:
    """Draw semi-transparent 3D triangles using UNIFORM_COLOR."""
    if len(verts) < 3:
        return
    import gpu
    from gpu_extras.batch import batch_for_shader

    shader = gpu.shader.from_builtin("UNIFORM_COLOR")
    batch = batch_for_shader(shader, "TRIS", {"pos": verts})
    gpu.state.blend_set("ALPHA")
    try:
        shader.bind()
        shader.uniform_float("color", color)
        batch.draw(shader)
    finally:
        gpu.state.blend_set("NONE")


def draw_rect_2d(
    x: float,
    y: float,
    width: float,
    height: float,
    color: tuple[float, float, float, float],
) -> None:
    """Draw a filled 2D rectangle in POST_PIXEL space using UNIFORM_COLOR."""
    import gpu
    from gpu_extras.batch import batch_for_shader

    verts = [
        (x, y),
        (x + width, y),
        (x + width, y + height),
        (x, y),
        (x + width, y + height),
        (x, y + height),
    ]
    shader = gpu.shader.from_builtin("UNIFORM_COLOR")
    batch = batch_for_shader(shader, "TRIS", {"pos": verts})
    gpu.state.blend_set("ALPHA")
    try:
        shader.bind()
        shader.uniform_float("color", color)
        batch.draw(shader)
    finally:
        gpu.state.blend_set("NONE")


class OverlayManager:
    """Manages persistent and modal SpaceView3D draw handlers safely."""

    def __init__(self) -> None:
        self.state = OverlayState()
        self.diagnostics_overlay: DiagnosticsOverlayData | None = None
        self._handle_3d = None
        self._handle_2d = None

    @property
    def is_registered(self) -> bool:
        return self._handle_3d is not None or self._handle_2d is not None

    def ensure_registered(self) -> None:
        """Attach POST_VIEW and POST_PIXEL handlers if not already attached."""
        import bpy

        if self._handle_3d is None:
            self._handle_3d = bpy.types.SpaceView3D.draw_handler_add(
                self._draw_3d_callback,
                (),
                "WINDOW",
                "POST_VIEW",
            )
        if self._handle_2d is None:
            self._handle_2d = bpy.types.SpaceView3D.draw_handler_add(
                self._draw_2d_callback,
                (),
                "WINDOW",
                "POST_PIXEL",
            )

    def unregister_all(self) -> None:
        """Detach all active draw handlers and clear transient modal state."""
        import bpy

        self.clear_modal_overlay()
        self.clear_diagnostics_overlay()
        if self._handle_3d is not None:
            try:
                bpy.types.SpaceView3D.draw_handler_remove(self._handle_3d, "WINDOW")
            except Exception:
                pass
            self._handle_3d = None
        if self._handle_2d is not None:
            try:
                bpy.types.SpaceView3D.draw_handler_remove(self._handle_2d, "WINDOW")
            except Exception:
                pass
            self._handle_2d = None

    def clear_modal_overlay(self) -> None:
        """Reset transient modal preview state without removing persistent scene overlays."""
        self.state = OverlayState()

    def set_diagnostics_overlay(self, report) -> None:
        """Store diagnostics geometry buffers from a DiagnosticsReport for viewport display."""
        if report is None:
            self.diagnostics_overlay = None
            return
        self.diagnostics_overlay = DiagnosticsOverlayData(
            object_name=report.object_name,
            non_manifold_edge_coords=list(report.non_manifold_edge_coords),
            inverted_tris=list(report.inverted_tris),
            thin_wall_tris=list(report.thin_wall_tris),
            overhang_tris=list(report.overhang_tris),
        )

    def clear_diagnostics_overlay(self) -> None:
        """Clear cached 3D print diagnostics overlay buffers."""
        self.diagnostics_overlay = None

    @staticmethod
    def tag_redraw_view3d(context=None) -> None:
        """Request redraw on 3D viewports safely (no-op in headless background)."""
        import bpy

        wm = getattr(context, "window_manager", None) or getattr(bpy.context, "window_manager", None)
        if wm is None:
            return
        for window in wm.windows:
            screen = getattr(window, "screen", None)
            if screen is None:
                continue
            for area in screen.areas:
                if area.type == "VIEW_3D":
                    area.tag_redraw()

    def _draw_3d_callback(self) -> None:
        import bpy
        from .print_volume import draw_diagnostics_overlay, draw_printer_volume
        from .snap_gizmos import draw_guides_3d, draw_modal_preview_3d

        context = bpy.context
        if getattr(context, "region", None) is None:
            return
        draw_printer_volume(context)
        draw_guides_3d(context)
        draw_diagnostics_overlay(context, self.diagnostics_overlay)
        if self._modal_visible(context.region):
            draw_modal_preview_3d(context, self.state)

    def _draw_2d_callback(self) -> None:
        import bpy
        from .snap_gizmos import draw_snap_marker_2d
        from .vcb_hud import draw_instruction_2d, draw_tooltip_2d, draw_vcb_hud_2d

        context = bpy.context
        if not self._modal_visible(context.region):
            return
        draw_snap_marker_2d(context, self.state)
        draw_tooltip_2d(context, self.state)
        draw_vcb_hud_2d(context, self.state)
        draw_instruction_2d(context, self.state)

    def _modal_visible(self, region) -> bool:
        return self.state.active and region is not None and self.state.region_id == region.as_pointer()


_MANAGER = OverlayManager()


def get_overlay_manager() -> OverlayManager:
    """Return the singleton OverlayManager instance."""
    return _MANAGER
