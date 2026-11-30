# SPDX-License-Identifier: GPL-3.0-or-later
"""Unit tests for 2-bridge hole splitting and clamped polygon offset math."""

from __future__ import annotations

import math
import os
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from isosketch_3d.geometry.plane import (
    compute_offset_polygon_2d,
    find_two_bridges_2d,
    polygon_signed_area_2d,
    segment_intersection_2d,
)


class TestBridgesAndOffset(unittest.TestCase):
    def _assert_simple_valid_faces(self, outer, hole, face_a, face_b) -> None:
        self.assertEqual(len(face_a), len(set(face_a)), "face_a must not repeat vertices")
        self.assertEqual(len(face_b), len(set(face_b)), "face_b must not repeat vertices")

        area_outer = polygon_signed_area_2d(outer)
        area_hole = polygon_signed_area_2d(hole)
        area_a = polygon_signed_area_2d(face_a)
        area_b = polygon_signed_area_2d(face_b)

        self.assertGreater(area_a, 0.0)
        self.assertGreater(area_b, 0.0)
        self.assertAlmostEqual(area_a + area_b + area_hole, area_outer, places=4)

        # Ensure neither face_a nor face_b has self-intersecting edges
        for poly in (face_a, face_b):
            n = len(poly)
            for i in range(n):
                a1, a2 = poly[i], poly[(i + 1) % n]
                for j in range(i + 2, n):
                    if i == 0 and j == n - 1:
                        continue
                    b1, b2 = poly[j], poly[(j + 1) % n]
                    kind, _, _, _ = segment_intersection_2d(a1, a2, b1, b2)
                    self.assertEqual(kind, "NONE", f"Self intersection between edges {i} and {j}")

    def test_two_bridges_square_with_rect_hole(self) -> None:
        outer = [(0.0, 0.0), (50.0, 0.0), (50.0, 50.0), (0.0, 50.0)]
        hole = [(15.0, 15.0), (35.0, 15.0), (35.0, 35.0), (15.0, 35.0)]
        fa, fb, bridges = find_two_bridges_2d(outer, hole)
        self.assertNotEqual(bridges[0][0], bridges[1][0])
        self.assertNotEqual(bridges[0][1], bridges[1][1])
        self._assert_simple_valid_faces(outer, hole, fa, fb)

    def test_two_bridges_with_32gon_circle_hole(self) -> None:
        outer = [(-25.0, -25.0), (25.0, -25.0), (25.0, 25.0), (-25.0, 25.0)]
        hole = [
            (5.0 * math.cos(2.0 * math.pi * i / 32), 5.0 * math.sin(2.0 * math.pi * i / 32))
            for i in range(32)
        ]
        fa, fb, _ = find_two_bridges_2d(outer, hole)
        self._assert_simple_valid_faces(outer, hole, fa, fb)

    def test_two_bridges_concave_l_shape(self) -> None:
        outer = [(0.0, 0.0), (40.0, 0.0), (40.0, 20.0), (20.0, 20.0), (20.0, 40.0), (0.0, 40.0)]
        hole = [(4.0, 4.0), (14.0, 4.0), (14.0, 14.0), (4.0, 14.0)]
        fa, fb, _ = find_two_bridges_2d(outer, hole)
        self._assert_simple_valid_faces(outer, hole, fa, fb)

    def test_offset_inward_outward_and_clamping(self) -> None:
        sq = [(0.0, 0.0), (20.0, 0.0), (20.0, 20.0), (0.0, 20.0)]

        # Inward 2.0 mm -> exact 16 x 16 mm
        inner, used_in, clamped_in = compute_offset_polygon_2d(sq, 2.0)
        self.assertFalse(clamped_in)
        self.assertAlmostEqual(used_in, 2.0, places=6)
        self.assertAlmostEqual(polygon_signed_area_2d(inner), 256.0, places=5)
        xs = [p[0] for p in inner]
        ys = [p[1] for p in inner]
        self.assertAlmostEqual(max(xs) - min(xs), 16.0, places=5)
        self.assertAlmostEqual(max(ys) - min(ys), 16.0, places=5)

        # Outward -2.0 mm -> exact 24 x 24 mm
        outer, used_out, clamped_out = compute_offset_polygon_2d(sq, -2.0)
        self.assertFalse(clamped_out)
        self.assertAlmostEqual(used_out, -2.0, places=6)
        self.assertAlmostEqual(polygon_signed_area_2d(outer), 576.0, places=5)

        # Excessive inward offset 15.0 mm on 20x20 -> must clamp cleanly (< 10.0 mm, > 0 area)
        clamped_pts, used_clamp, was_clamped = compute_offset_polygon_2d(sq, 15.0)
        self.assertTrue(was_clamped)
        self.assertLess(used_clamp, 10.0)
        self.assertGreater(polygon_signed_area_2d(clamped_pts), 0.0)


if __name__ == "__main__":
    unittest.main()
