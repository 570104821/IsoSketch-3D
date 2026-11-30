# SPDX-License-Identifier: GPL-3.0-or-later
"""Pure-Python unit tests for Push-Pull projection and 2D overlap/containment math."""

from __future__ import annotations

import os
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from isosketch_3d.geometry.plane import LocalPlane
from isosketch_3d.geometry.push_pull import (
    compute_non_parallel_plane_min_depth,
    polygon_contained_in_union_2d,
    polygons_overlap_interior_2d,
    project_ray_to_axis_line,
)


class TestPushPullMath(unittest.TestCase):
    def test_project_ray_to_axis_line(self) -> None:
        # Anchor at (0, 0, 10), axis +Z; horizontal ray at Z=25 pointing toward origin
        t = project_ray_to_axis_line(
            ray_origin=(100.0, 0.0, 25.0),
            ray_dir=(-1.0, 0.0, 0.0),
            anchor=(0.0, 0.0, 10.0),
            axis_dir=(0.0, 0.0, 1.0),
        )
        self.assertIsNotNone(t)
        self.assertAlmostEqual(t, 15.0, places=5)

        # Parallel ray returns None safely
        t_par = project_ray_to_axis_line(
            ray_origin=(0.0, 0.0, 50.0),
            ray_dir=(0.0, 0.0, -1.0),
            anchor=(0.0, 0.0, 10.0),
            axis_dir=(0.0, 0.0, 1.0),
        )
        self.assertIsNone(t_par)

    def test_polygons_overlap_interior_2d(self) -> None:
        sq_a = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
        sq_b_inside = [(2.0, 2.0), (8.0, 2.0), (8.0, 8.0), (2.0, 8.0)]
        sq_b_touch = [(10.0, 0.0), (20.0, 0.0), (20.0, 10.0), (10.0, 10.0)]
        sq_b_cross = [(5.0, 5.0), (15.0, 5.0), (15.0, 15.0), (5.0, 15.0)]

        self.assertTrue(polygons_overlap_interior_2d(sq_a, sq_b_inside))
        self.assertTrue(polygons_overlap_interior_2d(sq_a, sq_b_cross))
        self.assertFalse(polygons_overlap_interior_2d(sq_a, sq_b_touch))

    def test_polygon_contained_in_union_2d(self) -> None:
        # Two adjacent halves forming [0, 20] x [0, 10]
        left = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
        right = [(10.0, 0.0), (20.0, 0.0), (20.0, 10.0), (10.0, 10.0)]

        inner_spanning = [(4.0, 2.0), (16.0, 2.0), (16.0, 8.0), (4.0, 8.0)]
        outer_extending = [(4.0, 2.0), (22.0, 2.0), (22.0, 8.0), (4.0, 8.0)]

        self.assertTrue(polygon_contained_in_union_2d(inner_spanning, [left, right]))
        self.assertFalse(polygon_contained_in_union_2d(outer_extending, [left, right]))

    def test_non_parallel_plane_min_depth(self) -> None:
        plane = LocalPlane.world_xy(20.0)
        poly_2d = [(0.0, 0.0), (10.0, 0.0), (10.0, 10.0), (0.0, 10.0)]
        # Slanted plane passing through (0, 0, 15) with normal (-1/sqrt(2), 0, 1/sqrt(2)): x - z + 15 = 0 -> z = x + 15
        #Wait: at x=0 -> z=15 (depth 5); at x=10 -> z=25 (above). Actually plane z = 15 - 0.5*x has z=15 at x=0 (depth 5) and z=10 at x=10 (depth 10).
        import math
        n_obs = (0.5 / math.sqrt(1.25), 0.0, 1.0 / math.sqrt(1.25))
        d = compute_non_parallel_plane_min_depth(
            poly_2d,
            plane,
            obs_origin=(0.0, 0.0, 15.0),
            obs_normal=n_obs,
            push_dir=(0.0, 0.0, -1.0),
        )
        self.assertIsNotNone(d)
        self.assertAlmostEqual(d, 5.0, places=4)


if __name__ == "__main__":
    unittest.main()
