# SPDX-License-Identifier: GPL-3.0-or-later
"""IsoSketch 3D — SketchUp-style 2D outline, push-pull, and snapping in millimeters for Blender 4.5.17 LTS."""

from __future__ import annotations

try:
    import bpy
    from bpy.props import PointerProperty
    _HAS_BPY = True
except ImportError:  # Pure-Python unit-test environment
    bpy = None  # type: ignore[assignment]
    PointerProperty = None  # type: ignore[assignment]
    _HAS_BPY = False

if _HAS_BPY:
    from .gpu_overlay import get_overlay_manager
    from .i18n import register_translations, unregister_translations
    from .operators import ALL_OPERATOR_CLASSES
    from .ui import PANEL_CLASSES, PREF_CLASSES, register_tools, unregister_tools
    from .ui.preferences import IsoSketchSceneProps

    _CLASSES = PREF_CLASSES + ALL_OPERATOR_CLASSES + PANEL_CLASSES
else:
    _CLASSES = ()

_ADDON_KEYMAPS: list = []

_SKETCHUP_KEY_BINDINGS = (
    ("isosketch.select", "SPACE", "PRESS"),
    ("isosketch.draw_line", "L", "PRESS"),
    ("isosketch.draw_rect", "R", "PRESS"),
    ("isosketch.draw_circle", "C", "PRESS"),
    ("isosketch.offset", "F", "PRESS"),
    ("isosketch.push_pull", "P", "PRESS"),
    ("isosketch.bevel", "B", "PRESS"),
    ("isosketch.tape_measure", "T", "PRESS"),
)


def _clear_keymaps() -> None:
    for km, kmi in reversed(_ADDON_KEYMAPS):
        try:
            km.keymap_items.remove(kmi)
        except Exception:
            pass
    _ADDON_KEYMAPS.clear()


def refresh_optional_keymaps(enabled: bool) -> None:
    """Register or remove the optional SketchUp keymap without touching Blender defaults when disabled."""
    _clear_keymaps()
    if not enabled:
        return
    wm = bpy.context.window_manager
    kc = wm.keyconfigs.addon if wm is not None else None
    if kc is None:
        return
    km = kc.keymaps.new(name="3D View", space_type="VIEW_3D")
    for op_id, key_type, value in _SKETCHUP_KEY_BINDINGS:
        kmi = km.keymap_items.new(op_id, type=key_type, value=value)
        _ADDON_KEYMAPS.append((km, kmi))


def register() -> None:
    """Register classes, scene properties, WorkSpaceTools, GPU overlay, and translations."""
    for cls in _CLASSES:
        bpy.utils.register_class(cls)

    bpy.types.Scene.isosketch = PointerProperty(type=IsoSketchSceneProps)
    register_tools()

    use_su_keymap = False
    try:
        addon = bpy.context.preferences.addons.get(__package__)
        if addon and addon.preferences:
            use_su_keymap = bool(addon.preferences.use_sketchup_keymap)
    except Exception:
        use_su_keymap = False
    refresh_optional_keymaps(use_su_keymap)

    get_overlay_manager().ensure_registered()
    register_translations(__name__)


def unregister() -> None:
    """Unregister translations, GPU handlers, keymaps, tools, properties, and classes in reverse order."""
    unregister_translations(__name__)
    get_overlay_manager().unregister_all()
    _clear_keymaps()
    unregister_tools()

    if hasattr(bpy.types.Scene, "isosketch"):
        del bpy.types.Scene.isosketch

    for cls in reversed(_CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except Exception:
            pass
