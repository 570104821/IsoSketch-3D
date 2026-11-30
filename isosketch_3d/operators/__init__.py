# SPDX-License-Identifier: GPL-3.0-or-later
"""Operators package for IsoSketch 3D."""

from __future__ import annotations

from .op_draw_2d import DRAW_2D_CLASSES
from .op_model_3d import MODEL_3D_CLASSES
from .op_print3d import PRINT3D_CLASSES
from .op_scene import SCENE_CLASSES

ALL_OPERATOR_CLASSES = SCENE_CLASSES + DRAW_2D_CLASSES + MODEL_3D_CLASSES + PRINT3D_CLASSES

__all__ = [
    "ALL_OPERATOR_CLASSES",
    "DRAW_2D_CLASSES",
    "MODEL_3D_CLASSES",
    "PRINT3D_CLASSES",
    "SCENE_CLASSES",
]
