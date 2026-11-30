# SPDX-License-Identifier: GPL-3.0-or-later
"""Unit tests for LocalPlane 2D/3D math, intersections, and isometric view presets."""

from __future__ import annotations

import math
import os
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from isosketch_3d.core.scene_setup import get_view_preset_euler_rad, get_view_preset_quaternion
from isosketch_3d.geometry.plane import (
    LocalPlane,
    point_in_polygon_2d,
    polygon_signed_area_2d,
    segment_intersection_2d,
)


class TestLocalPlane(unittest.TestCase):
    def test_roundtrip_on_world_and_tilted_planes(self) -> None:
        planes = [
            LocalPlane.world_xy(0.0),
            LocalPlane.world_xy(15.0),
            LocalPlane.from_origin_and_normal((10.0, 20.0, 5.0), (1.0, 0.0, 0.0)),
            LocalPlane.from_origin_and_normal((3.0, -4.0, 7.0), (1.0, 1.0, 1.0)),
            LocalPlane.from_origin_and_normal((0.0, 0.0, 0.0), (0.0, -1.0, 1.0)),
        ]
        for pl in planes:
            # Orthonormality check
            dot_uv = sum(a * b for a, b in zip(pl.u_axis, pl.v_axis))
            dot_un = sum(a * b for a, b in zip(pl.u_axis, pl.normal))
            dot_vn = sum(a * b for a, b in zip(pl.v_axis, pl.normal))
            self.assertAlmostEqual(dot_uv, 0.0, places=9)
            self.assertAlmostEqual(dot_un, 0.0, places=9)
            self.assertAlmostEqual(dot_vn, 0.0, places=9)

            for u, v in ((0.0, 0.0), (12.34, -56.78), (-0.5, 42.1)):
                p3 = pl.to_3d(u, v)
                self.assertTrue(pl.is_coplanar(p3, eps=1e-9))
                u2, v2 = pl.to_2d(p3)
                self.assertAlmostEqual(u, u2, places=9)
                self.assertAlmostEqual(v, v2, places=9)

    def test_ray_intersection(self) -> None:
        pl = LocalPlane.world_xy(10.0)
        hit = pl.intersect_ray((5.0, -3.0, 50.0), (0.0, 0.0, -1.0))
        self.assertIsNotNone(hit)
        self.assertAlmostEqual(hit[0], 5.0, places=9)
        self.assertAlmostEqual(hit[1], -3.0, places=9)
        self.assertAlmostEqual(hit[2], 10.0, places=9)
        # Parallel ray returns None
        self.assertIsNone(pl.intersect_ray((0.0, 0.0, 20.0), (1.0, 0.0, 0.0)))

    def test_segment_intersections_2d(self) -> None:
        kind, t, u, pt = segment_intersection_2d((0.0, 0.0), (10.0, 10.0), (0.0, 10.0), (10.0, 0.0))
        self.assertEqual(kind, "POINT")
        self.assertAlmostEqual(t, 0.5, places=6)
        self.assertAlmostEqual(u, 0.5, places=6)
        self.assertAlmostEqual(pt[0], 5.0, places=6)
        self.assertAlmostEqual(pt[1], 5.0, places=6)

        # T-junction
        kind2, t2, u2, pt2 = segment_intersection_2d((0.0, 5.0), (5.0, 5.0), (5.0, 0.0), (5.0, 10.0))
        self.assertEqual(kind2, "POINT")
        self.assertAlmostEqual(pt2[0], 5.0, places=6)
        self.assertAlmostEqual(pt2[1], 5.0, places=6)

        # Collinear overlap
        kind3, _, _, _ = segment_intersection_2d((0.0, 0.0), (10.0, 0.0), (4.0, 0.0), (12.0, 0.0))
        self.assertEqual(kind3, "OVERLAP")

        # Parallel disjoint
        kind4, _, _, _ = segment_intersection_2d((0.0, 0.0), (10.0, 0.0), (0.0, 2.0), (10.0, 2.0))
        self.assertEqual(kind4, "NONE")

    def test_point_in_polygon(self) -> None:
        sq = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
        self.assertEqual(point_in_polygon_2d((5.0, 5.0), sq), 1)
        self.assertEqual(point_in_polygon_2d((0.0, 5.0), sq), 0)
        self.assertEqual(point_in_polygon_2d((-1.0, 5.0), sq), -1)
        self.assertAlmostEqual(polygon_signed_area_2d(sq), 100.0, places=9)

    def test_isometric_view_presets(self) -> None:
        rx, ry, rz = get_view_preset_euler_rad("ISO_SE")
        # Isometric tilt from Z = acos(1/sqrt(3)) ~= 54.7356 deg (elevation = 35.2644 deg)
        self.assertAlmostEqual(math.degrees(rx), 54.735610317, places=5)
        self.assertAlmostEqual(math.degrees(rz), -45.0, places=5)
        q = get_view_preset_quaternion("ISO_NE")
        self.assertAlmostEqual(sum(c * c for c in q), 1.0, places=9)


if __name__ == "__main__":
    unittest.main()
