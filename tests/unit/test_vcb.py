# SPDX-License-Identifier: GPL-3.0-or-later
"""Unit tests for the VCB parser and keyboard controller (RF-04)."""

from __future__ import annotations

import os
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
if REPO_ROOT not in sys.path:
    sys.path.insert(0, REPO_ROOT)

from isosketch_3d.core.vcb import VCBController, parse_single_length, parse_vcb_input


class TestVCBParser(unittest.TestCase):
    def test_single_lengths_en_and_ptbr(self) -> None:
        self.assertAlmostEqual(parse_single_length("15"), 15.0)
        self.assertAlmostEqual(parse_single_length("12.5"), 12.5)
        self.assertAlmostEqual(parse_single_length("12,5"), 12.5)
        self.assertAlmostEqual(parse_single_length("-8"), -8.0)
        self.assertAlmostEqual(parse_single_length("-4,25"), -4.25)
        self.assertAlmostEqual(parse_single_length("2cm"), 20.0)
        self.assertAlmostEqual(parse_single_length("1.5cm"), 15.0)
        self.assertAlmostEqual(parse_single_length("0.05m"), 50.0)
        self.assertAlmostEqual(parse_single_length("12.5 mm"), 12.5)

    def test_pairs_semicolon_and_comma(self) -> None:
        r1 = parse_vcb_input("20;30", expect_pair=True)
        self.assertEqual(r1.kind, "pair")
        self.assertEqual(r1.values, (20.0, 30.0))

        r2 = parse_vcb_input("20.5;30.2", expect_pair=True)
        self.assertEqual(r2.kind, "pair")
        self.assertAlmostEqual(r2.values[0], 20.5)
        self.assertAlmostEqual(r2.values[1], 30.2)

        r3 = parse_vcb_input("20,5;30,2", expect_pair=True)
        self.assertEqual(r3.kind, "pair")
        self.assertAlmostEqual(r3.values[0], 20.5)
        self.assertAlmostEqual(r3.values[1], 30.2)

        r4 = parse_vcb_input("40,25", expect_pair=True)
        self.assertEqual(r4.kind, "pair")
        self.assertEqual(r4.values, (40.0, 25.0))

        # When expect_pair=False, comma is treated as PT-BR decimal separator
        r5 = parse_vcb_input("12,5", expect_pair=False)
        self.assertEqual(r5.kind, "scalar")
        self.assertAlmostEqual(r5.values[0], 12.5)

    def test_segments(self) -> None:
        r1 = parse_vcb_input("32s")
        self.assertEqual(r1.kind, "segments")
        self.assertEqual(r1.segments, 32)

        r2 = parse_vcb_input("6S")
        self.assertEqual(r2.kind, "segments")
        self.assertEqual(r2.segments, 6)

        r_bad = parse_vcb_input("2s")
        self.assertEqual(r_bad.kind, "invalid")

        # Bevel segment range allows 1s and 2s when min_segments=1
        r_chamfer = parse_vcb_input("1s", min_segments=1, max_segments=32)
        self.assertEqual(r_chamfer.kind, "segments")
        self.assertEqual(r_chamfer.segments, 1)

        r_fillet2 = parse_vcb_input("2s", min_segments=1, max_segments=32)
        self.assertEqual(r_fillet2.kind, "segments")
        self.assertEqual(r_fillet2.segments, 2)

        r_fillet8 = parse_vcb_input("8s", min_segments=1, max_segments=32)
        self.assertEqual(r_fillet8.kind, "segments")
        self.assertEqual(r_fillet8.segments, 8)

    def test_invalid_inputs(self) -> None:
        for bad in ("", "abc", "nan", "inf", "10;20;30", "10;"):
            res = parse_vcb_input(bad, expect_pair=True)
            self.assertEqual(res.kind, "invalid", f"Expected invalid for {bad!r}")


class TestVCBController(unittest.TestCase):
    def test_typing_backspace_and_two_stage_esc(self) -> None:
        ctrl = VCBController(label="Dimensions", expect_pair=True)
        self.assertEqual(ctrl.handle_event("FOUR", "4"), "UPDATED")
        self.assertEqual(ctrl.handle_event("ZERO", "0"), "UPDATED")
        self.assertEqual(ctrl.handle_event("SEMI_COLON", ";"), "UPDATED")
        self.assertEqual(ctrl.handle_event("TWO", "2"), "UPDATED")
        self.assertEqual(ctrl.handle_event("FIVE", "5"), "UPDATED")
        self.assertEqual(ctrl.buffer, "40;25")

        self.assertEqual(ctrl.handle_event("BACK_SPACE", ""), "UPDATED")
        self.assertEqual(ctrl.buffer, "40;2")
        self.assertEqual(ctrl.handle_event("FIVE", "5"), "UPDATED")
        self.assertEqual(ctrl.handle_event("RET", ""), "COMMIT")

        parsed = ctrl.parse()
        self.assertEqual(parsed.kind, "pair")
        self.assertEqual(parsed.values, (40.0, 25.0))

        # First ESC clears buffer; second ESC cancels operator
        self.assertEqual(ctrl.handle_event("ESC", ""), "CLEARED_BUFFER")
        self.assertEqual(ctrl.buffer, "")
        self.assertEqual(ctrl.handle_event("ESC", ""), "CANCEL_OP")

    def test_numpad_fallback(self) -> None:
        ctrl = VCBController(label="Length", expect_pair=False)
        self.assertEqual(ctrl.handle_event("NUMPAD_1", ""), "UPDATED")
        self.assertEqual(ctrl.handle_event("NUMPAD_2", ""), "UPDATED")
        self.assertEqual(ctrl.handle_event("NUMPAD_PERIOD", ""), "UPDATED")
        self.assertEqual(ctrl.handle_event("NUMPAD_5", ""), "UPDATED")
        self.assertEqual(ctrl.handle_event("NUMPAD_ENTER", ""), "COMMIT")
        parsed = ctrl.parse()
        self.assertAlmostEqual(parsed.values[0], 12.5)


if __name__ == "__main__":
    unittest.main()
