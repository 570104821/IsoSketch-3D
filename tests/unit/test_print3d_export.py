# SPDX-License-Identifier: GPL-3.0-or-later
"""Pure-Python unit tests for 3D print diagnostics math and 3MF ZIP/XML writer."""

from __future__ import annotations

import os
import sys
import tempfile
import unittest
import zipfile

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from isosketch_3d.print3d.diagnostics import (
    compute_overhang_angle_deg,
    is_overhang_face,
    scale_to_millimeters,
)
from isosketch_3d.print3d.export_3mf import (
    Mesh3MFEntry,
    parse_3mf_package,
    write_3mf_package,
)


def _box_mesh_entry(name: str, sx: float, sy: float, sz: float, ox: float = 0.0) -> Mesh3MFEntry:
    verts = [
        (ox, 0.0, 0.0),
        (ox + sx, 0.0, 0.0),
        (ox + sx, sy, 0.0),
        (ox, sy, 0.0),
        (ox, 0.0, sz),
        (ox + sx, 0.0, sz),
        (ox + sx, sy, sz),
        (ox, sy, sz),
    ]
    tris = [
        (0, 2, 1), (0, 3, 2),
        (4, 5, 6), (4, 6, 7),
        (0, 1, 5), (0, 5, 4),
        (1, 2, 6), (1, 6, 5),
        (2, 3, 7), (2, 7, 6),
        (3, 0, 4), (3, 4, 7),
    ]
    return Mesh3MFEntry(name=name, vertices_mm=verts, triangles=tris)


class TestDiagnosticsMathAndScale(unittest.TestCase):
    def test_scale_to_millimeters(self) -> None:
        self.assertAlmostEqual(scale_to_millimeters(0.001), 1.0, places=9)
        self.assertAlmostEqual(scale_to_millimeters(1.0), 1000.0, places=9)

    def test_overhang_angle_and_build_plate_exclusion(self) -> None:
        # Upward or vertical faces have 0 deg overhang
        self.assertAlmostEqual(compute_overhang_angle_deg(1.0), 0.0, places=6)
        self.assertAlmostEqual(compute_overhang_angle_deg(0.0), 0.0, places=6)
        self.assertFalse(is_overhang_face(0.0, [0.0, 10.0], threshold_deg=45.0))

        # 45-degree chamfer downward face is safe at 45 deg threshold
        nz_45 = -(2.0 ** -0.5)
        self.assertAlmostEqual(compute_overhang_angle_deg(nz_45), 45.0, places=4)
        self.assertFalse(is_overhang_face(nz_45, [5.0, 8.0], threshold_deg=45.0))

        # 60-degree downward overhang above build plate is flagged
        nz_60 = -(3.0 ** 0.5) / 2.0
        self.assertAlmostEqual(compute_overhang_angle_deg(nz_60), 60.0, places=4)
        self.assertTrue(is_overhang_face(nz_60, [5.0, 8.0], threshold_deg=45.0))

        # 90-degree horizontal suspended face at z=5 mm is flagged
        self.assertAlmostEqual(compute_overhang_angle_deg(-1.0), 90.0, places=4)
        self.assertTrue(is_overhang_face(-1.0, [5.0, 5.0, 5.0, 5.0], threshold_deg=45.0))

        # 90-degree base face resting on build plate Z=0 is NOT flagged
        self.assertFalse(is_overhang_face(-1.0, [0.0, 0.0, 0.0, 0.0], threshold_deg=45.0))


class TestThreeMFWriter(unittest.TestCase):
    def test_write_and_parse_single_and_multi_solid_3mf(self) -> None:
        with tempfile.TemporaryDirectory() as tmpdir:
            out_path = os.path.join(tmpdir, "parts")
            entries = [
                _box_mesh_entry("Box <A & B>", 30.0, 20.0, 10.0, ox=0.0),
                _box_mesh_entry("Lid_01", 15.0, 15.0, 4.0, ox=50.0),
            ]
            res = write_3mf_package(out_path, entries)
            self.assertTrue(res["filepath"].endswith(".3mf"))
            self.assertEqual(res["object_count"], 2)
            self.assertEqual(res["total_triangles"], 24)

            # Verify no ns0: namespace artifacts inside raw XML
            with zipfile.ZipFile(res["filepath"], "r") as zf:
                model_text = zf.read("3D/3dmodel.model").decode("utf-8")
                self.assertNotIn("ns0:", model_text)
                self.assertIn('unit="millimeter"', model_text)

            parsed = parse_3mf_package(res["filepath"])
            self.assertEqual(parsed["unit"], "millimeter")
            self.assertEqual(len(parsed["objects"]), 2)
            self.assertEqual(parsed["build_items"], ["1", "2"])
            self.assertEqual(parsed["objects"][0]["name"], "Box <A & B>")

            bx0 = parsed["objects"][0]["bbox_mm"]
            self.assertAlmostEqual(bx0[0], 30.0, places=5)
            self.assertAlmostEqual(bx0[1], 20.0, places=5)
            self.assertAlmostEqual(bx0[2], 10.0, places=5)

            bx1 = parsed["objects"][1]["bbox_mm"]
            self.assertAlmostEqual(bx1[0], 15.0, places=5)
            self.assertAlmostEqual(bx1[1], 15.0, places=5)
            self.assertAlmostEqual(bx1[2], 4.0, places=5)


if __name__ == "__main__":
    unittest.main()
