# SPDX-License-Identifier: GPL-3.0-or-later
"""Internationalization (i18n) registry for IsoSketch 3D."""

from __future__ import annotations

from .pt_br import TRANSLATIONS

_registered_key: str | None = None


def register_translations(module_name: str) -> None:
    """Register the extension translation dictionary with Blender."""
    global _registered_key
    try:
        import bpy
    except ImportError:
        return
    if _registered_key is not None:
        unregister_translations()
    bpy.app.translations.register(module_name, TRANSLATIONS)
    _registered_key = module_name


def unregister_translations(module_name: str | None = None) -> None:
    """Unregister previously registered translations."""
    global _registered_key
    try:
        import bpy
    except ImportError:
        return
    key = module_name or _registered_key
    if key:
        try:
            bpy.app.translations.unregister(key)
        except Exception:
            pass
    _registered_key = None
