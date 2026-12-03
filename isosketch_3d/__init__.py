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
    from .core.scene_setup import cancel_sidebar_focus
    from .gpu_overlay import get_overlay_manager
    from .i18n import register_translations, unregister_translations
    from .operators import ALL_OPERATOR_CLASSES
    from .operators.op_draw_2d import clear_active_modal
    from .ui import PANEL_CLASSES, PREF_CLASSES, register_tools, unregister_tools
    from .ui.preferences import IsoSketchSceneProps
    from .ui.tools import TOOL_OPERATOR_CLASSES, register_shortcuts, unregister_shortcuts

    _CLASSES = PREF_CLASSES + ALL_OPERATOR_CLASSES + TOOL_OPERATOR_CLASSES + PANEL_CLASSES
else:
    _CLASSES = ()

def register() -> None:
    """Register classes, scene properties, WorkSpaceTools, GPU overlay, and translations."""
    for cls in _CLASSES:
        bpy.utils.register_class(cls)

    bpy.types.Scene.isosketch = PointerProperty(type=IsoSketchSceneProps)
    register_tools()

    register_shortcuts()
    get_overlay_manager().ensure_registered()
    register_translations(__name__)


def unregister() -> None:
    """Unregister translations, GPU handlers, keymaps, tools, properties, and classes in reverse order."""
    unregister_translations(__name__)
    cancel_sidebar_focus()
    clear_active_modal()
    get_overlay_manager().unregister_all()
    unregister_shortcuts()
    unregister_tools()

    if hasattr(bpy.types.Scene, "isosketch"):
        del bpy.types.Scene.isosketch

    for cls in reversed(_CLASSES):
        try:
            bpy.utils.unregister_class(cls)
        except Exception:
            pass
