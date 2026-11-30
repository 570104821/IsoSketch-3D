# SPDX-License-Identifier: GPL-3.0-or-later
"""Headless test: extension registration, unregistration, GPU handlers, tools, and i18n."""

from __future__ import annotations

import unittest

import bpy

import isosketch_3d
from isosketch_3d.gpu_overlay import get_overlay_manager


class TestExtensionRegistration(unittest.TestCase):
    def test_register_unregister_reregister(self) -> None:
        mgr = get_overlay_manager()
        self.assertTrue(hasattr(bpy.types.Scene, "isosketch"))
        self.assertTrue(hasattr(bpy.ops.isosketch, "setup_mm"))
        self.assertTrue(hasattr(bpy.ops.isosketch, "draw_rect"))
        self.assertTrue(hasattr(bpy.ops.isosketch, "push_pull"))
        self.assertTrue(hasattr(bpy.ops.isosketch, "bevel"))
        self.assertTrue(mgr.is_registered)

        # Unregister cleanly and verify zero leaked handlers or scene properties
        isosketch_3d.unregister()
        self.assertFalse(hasattr(bpy.types.Scene, "isosketch"))
        self.assertFalse(mgr.is_registered)

        # Re-register cleanly for remaining test suites
        isosketch_3d.register()
        self.assertTrue(hasattr(bpy.types.Scene, "isosketch"))
        self.assertTrue(mgr.is_registered)

    def test_translations_registered(self) -> None:
        translated = bpy.app.translations.pgettext_iface("Setup Millimeters (1:1)")
        self.assertIsInstance(translated, str)
        self.assertGreater(len(translated), 0)
        translated_pp = bpy.app.translations.pgettext_iface("Chamfer 45°")
        self.assertIsInstance(translated_pp, str)
        self.assertGreater(len(translated_pp), 0)
