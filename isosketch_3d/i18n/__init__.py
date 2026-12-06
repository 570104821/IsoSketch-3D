# SPDX-License-Identifier: GPL-3.0-or-later
"""Internationalization (i18n) registry for IsoSketch 3D.

Each locale lives in a sibling module of this package and exposes a
``TRANSLATIONS`` dictionary keyed by the Blender locale identifier, using the
``(context, msgid) -> msgstr`` shape expected by ``bpy.app.translations``::

    TRANSLATIONS = {"zh_HANS": {("*", "Run Diagnostics"): "运行诊断"}}

The tables are merged below into the single payload handed to
``bpy.app.translations.register``. Shipping a new language means adding the
locale module and one entry to ``_LOCALE_TABLES``.
"""

from __future__ import annotations

from .pt_br import TRANSLATIONS as _PT_BR_TABLE
from .zh_cn import TRANSLATIONS as _ZH_HANS_TABLE

_LOCALE_TABLES: tuple[dict[str, dict[tuple[str, str], str]], ...] = (
    _PT_BR_TABLE,
    _ZH_HANS_TABLE,
)

TRANSLATIONS: dict[str, dict[tuple[str, str], str]] = {}

for _table in _LOCALE_TABLES:
    for _locale, _entries in _table.items():
        TRANSLATIONS.setdefault(_locale, {}).update(_entries)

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
