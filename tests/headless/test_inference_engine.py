# SPDX-License-Identifier: GPL-3.0-or-later
"""Headless test: RF-03 Inference Engine priority, axis locks, Shift lock, hover, and < 16 ms 50k benchmark."""

from __future__ import annotations

import math
import time
import unittest

import bmesh
import bpy

from isosketch_3d.core.inference import AxisLockMode, InferenceEngine, SnapType
from isosketch_3d.core.solid_manager import add_guide_line, commit_bmesh, ensure_target_solid, open_bmesh
from isosketch_3d.geometry.plane import LocalPlane
from isosketch_3d.geometry.shapes_2d import create_circle
from tests.headless.helpers import clear_scene


def _ortho_top_project(pt3):
    """Deterministic orthographic top-down projection (10 px/mm centered at 500,500)."""
    return (500.0 + pt3[0] * 10.0, 500.0 + pt3[1] * 10.0)


def _ray_at_xy(x: float, y: float):
    return ((x, y, 200.0), (0.0, 0.0, -1.0))


class TestInferenceEngine(unittest.TestCase):
    def setUp(self) -> None:
        clear_scene()
        bpy.ops.isosketch.setup_mm()

    def test_snap_priority_hierarchy(self) -> None:
        obj = ensure_target_solid(bpy.context)
        bm, is_edit = open_bmesh(obj)
        bmesh.ops.create_cube(bm, size=20.0)
        # Cube corners at (+/-10, +/-10, +/-10). Add circle of r=4 centered at (0,0,10)
        top_plane = LocalPlane.world_xy(10.0)
        create_circle(bm, (0.0, 0.0, 10.0), 4.0, 16, top_plane, obj=obj)
        commit_bmesh(obj, bm, is_edit)

        # Add a guide line passing through (0, -5, 10) -> (15, 5, 10)
        add_guide_line(bpy.context.scene, (-10.0, -5.0, 10.0), (10.0, -5.0, 10.0), is_infinite=True)

        engine = InferenceEngine()
        deps = bpy.context.evaluated_depsgraph_get()
        scene = bpy.context.scene

        # 1. Endpoint (10, 10, 10) within 12 px (offset by 0.5 mm = 5 px)
        ro, rd = _ray_at_xy(10.4, 9.7)
        r_ep = engine.query_ray(scene, deps, ro, rd, _ortho_top_project, _ortho_top_project((10.4, 9.7, 10.0)))
        self.assertEqual(r_ep.snap_type, SnapType.ENDPOINT)
        self.assertAlmostEqual(r_ep.point[0], 10.0, places=3)
        self.assertAlmostEqual(r_ep.point[1], 10.0, places=3)

        # 2. Circle Center (0, 0, 10)
        ro, rd = _ray_at_xy(0.3, -0.2)
        r_cc = engine.query_ray(scene, deps, ro, rd, _ortho_top_project, _ortho_top_project((0.3, -0.2, 10.0)))
        self.assertEqual(r_cc.snap_type, SnapType.CIRCLE_CENTER)
        self.assertAlmostEqual(r_cc.point[0], 0.0, places=3)
        self.assertAlmostEqual(r_cc.point[1], 0.0, places=3)

        # 3. Midpoint of edge (10, -10, 10)-(10, 10, 10) -> (10, 0, 10)
        ro, rd = _ray_at_xy(9.8, 0.2)
        r_mid = engine.query_ray(scene, deps, ro, rd, _ortho_top_project, _ortho_top_project((9.8, 0.2, 10.0)))
        self.assertEqual(r_mid.snap_type, SnapType.MIDPOINT)
        self.assertAlmostEqual(r_mid.point[0], 10.0, places=3)
        self.assertAlmostEqual(r_mid.point[1], 0.0, places=3)

        # 4. On Edge near (10, 5.0, 10)
        ro, rd = _ray_at_xy(9.9, 5.0)
        r_edge = engine.query_ray(scene, deps, ro, rd, _ortho_top_project, _ortho_top_project((9.9, 5.0, 10.0)))
        self.assertEqual(r_edge.snap_type, SnapType.ON_EDGE)
        self.assertAlmostEqual(r_edge.point[0], 10.0, places=2)

        # 5. On Face at (2.0, 6.0, 10.0)
        ro, rd = _ray_at_xy(2.0, 6.0)
        r_face = engine.query_ray(scene, deps, ro, rd, _ortho_top_project, _ortho_top_project((2.0, 6.0, 10.0)))
        self.assertEqual(r_face.snap_type, SnapType.ON_FACE)

        # 6. Grid snap fallback on empty space
        scene.isosketch.grid_snap_enabled = True
        scene.isosketch.grid_step_mm = 5.0
        ro, rd = _ray_at_xy(33.4, 21.8)
        r_grid = engine.query_ray(scene, deps, ro, rd, _ortho_top_project, _ortho_top_project((33.4, 21.8, 0.0)))
        self.assertEqual(r_grid.snap_type, SnapType.GRID)
        self.assertAlmostEqual(r_grid.point[0], 35.0, places=3)
        self.assertAlmostEqual(r_grid.point[1], 20.0, places=3)

    def test_axis_lock_shift_contextual_lock_and_hover(self) -> None:
        obj = ensure_target_solid(bpy.context)
        bm, is_edit = open_bmesh(obj)
        bmesh.ops.create_cube(bm, size=20.0)
        commit_bmesh(obj, bm, is_edit)

        engine = InferenceEngine()
        deps = bpy.context.evaluated_depsgraph_get()
        scene = bpy.context.scene

        anchor = (0.0, 0.0, 10.0)
        # Lock X axis via Right Arrow
        mode = engine.update_axis_lock_key("RIGHT_ARROW")
        self.assertEqual(mode, AxisLockMode.X)

        # Move cursor over distant vertex (10, 10, 10) -> must project strictly onto X axis (10, 0, 10)
        ro, rd = _ray_at_xy(10.0, 10.0)
        res = engine.query_ray(
            scene, deps, ro, rd, _ortho_top_project, _ortho_top_project((10.0, 10.0, 10.0)), anchor_point=anchor
        )
        self.assertEqual(res.axis_lock, AxisLockMode.X)
        self.assertAlmostEqual(res.point[0], 10.0, places=3)
        self.assertAlmostEqual(res.point[1], 0.0, places=3)
        self.assertAlmostEqual(res.point[2], 10.0, places=3)

        # Press Right Arrow again -> unlocks
        self.assertEqual(engine.update_axis_lock_key("RIGHT_ARROW"), AxisLockMode.NONE)

        # Shift contextual lock along Y direction from anchor
        engine.update_axis_lock_key("LEFT_ARROW")
        res_y = engine.query_ray(
            scene, deps, *_ray_at_xy(0.0, 5.0), _ortho_top_project, _ortho_top_project((0.0, 5.0, 10.0)), anchor_point=anchor
        )
        engine.set_shift_lock(True, current_result=res_y, anchor_point=anchor)
        engine.update_axis_lock_key("LEFT_ARROW")  # Even after releasing arrow, Shift holds Y lock!
        res_shift = engine.query_ray(
            scene, deps, *_ray_at_xy(10.0, 10.0), _ortho_top_project, _ortho_top_project((10.0, 10.0, 10.0)), anchor_point=anchor
        )
        self.assertTrue(res_shift.shift_locked)
        self.assertAlmostEqual(res_shift.point[0], 0.0, places=3)
        self.assertAlmostEqual(res_shift.point[1], 10.0, places=3)
        engine.set_shift_lock(False)
        engine.clear_hover()

        # Hover inference >= 0.25 s over vertex (10, 10, 10), then move along X to (30, 10, 10)
        ro_v, rd_v = _ray_at_xy(10.0, 10.0)
        engine.query_ray(scene, deps, ro_v, rd_v, _ortho_top_project, _ortho_top_project((10.0, 10.0, 10.0)), now=1.0)
        engine.query_ray(scene, deps, ro_v, rd_v, _ortho_top_project, _ortho_top_project((10.0, 10.0, 10.0)), now=1.30)
        self.assertIsNotNone(engine.pinned_hover_point)
        ro_far, rd_far = _ray_at_xy(30.0, 10.02)
        r_hover = engine.query_ray(
            scene,
            deps,
            ro_far,
            rd_far,
            _ortho_top_project,
            _ortho_top_project((30.0, 10.02, 10.0)),
            working_plane=LocalPlane.world_xy(10.0),
            now=1.35,
        )
        self.assertIn("From Point", r_hover.label)
        self.assertGreater(len(r_hover.guide_lines), 0)

    def test_latency_under_16ms_for_50k_faces(self) -> None:
        obj = ensure_target_solid(bpy.context)
        bm, is_edit = open_bmesh(obj)
        # 160x160 grid -> 25,600 quads -> triangulate -> 51,200 triangles (> 50k faces)
        bmesh.ops.create_grid(bm, x_segments=160, y_segments=160, size=100.0)
        bmesh.ops.triangulate(bm, faces=list(bm.faces))
        commit_bmesh(obj, bm, is_edit)
        self.assertGreaterEqual(len(obj.data.polygons), 50000)

        engine = InferenceEngine()
        deps = bpy.context.evaluated_depsgraph_get()
        scene = bpy.context.scene

        # Warm up BVH cache once (matches PRD RNF-01: BVH cached across mouse move frames)
        ro0, rd0 = _ray_at_xy(10.0, 10.0)
        engine.query_ray(scene, deps, ro0, rd0, _ortho_top_project, _ortho_top_project((10.0, 10.0, 0.0)))

        timings_ms: list[float] = []
        for k in range(30):
            x = -40.0 + k * 2.5
            y = -30.0 + k * 2.0
            ro, rd = _ray_at_xy(x, y)
            t0 = time.perf_counter()
            engine.query_ray(scene, deps, ro, rd, _ortho_top_project, _ortho_top_project((x, y, 0.0)))
            timings_ms.append((time.perf_counter() - t0) * 1000.0)

        avg_ms = sum(timings_ms) / len(timings_ms)
        p95_ms = sorted(timings_ms)[int(0.95 * len(timings_ms)) - 1]
        print(f"[BENCHMARK 51.2k faces] avg={avg_ms:.2f} ms, p95={p95_ms:.2f} ms")
        self.assertLess(avg_ms, 16.0)
        self.assertLess(p95_ms, 16.0)
