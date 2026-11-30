# SPDX-License-Identifier: GPL-3.0-or-later
"""Shared constants, tolerances, colors, and presets for IsoSketch 3D."""

from __future__ import annotations

# Geometric & numerical tolerances (in millimeters / radians)
EPSILON_DIST: float = 1e-4
EPSILON_ANGLE: float = 1e-4
EPSILON_AREA: float = 1e-6
THROUGH_CUT_TOL: float = 1e-3

# Snap capture radii in logical pixels (PRD RF-03)
SNAP_RADIUS_ENDPOINT_PX: float = 12.0
SNAP_RADIUS_INTERSECTION_PX: float = 11.0
SNAP_RADIUS_CIRCLE_CENTER_PX: float = 11.0
SNAP_RADIUS_MIDPOINT_PX: float = 10.0
SNAP_RADIUS_EDGE_PX: float = 8.0
SNAP_RADIUS_GUIDE_PX: float = 8.0

# Snap indicator colors (RGBA)
COLOR_SNAP_ENDPOINT: tuple[float, float, float, float] = (0.133, 0.773, 0.369, 1.0)       # #22C55E
COLOR_SNAP_INTERSECTION: tuple[float, float, float, float] = (0.976, 0.451, 0.086, 1.0)   # #F97316
COLOR_SNAP_CIRCLE_CENTER: tuple[float, float, float, float] = (0.925, 0.282, 0.600, 1.0)  # #EC4899
COLOR_SNAP_MIDPOINT: tuple[float, float, float, float] = (0.024, 0.714, 0.831, 1.0)       # #06B6D4
COLOR_SNAP_ON_EDGE: tuple[float, float, float, float] = (0.937, 0.267, 0.267, 1.0)        # #EF4444
COLOR_SNAP_ON_GUIDE: tuple[float, float, float, float] = (0.392, 0.455, 0.545, 1.0)       # #64748B
COLOR_SNAP_ON_FACE: tuple[float, float, float, float] = (0.231, 0.510, 0.965, 1.0)        # #3B82F6
COLOR_SNAP_GRID: tuple[float, float, float, float] = (0.65, 0.65, 0.65, 0.9)

# Axis lock & guide line colors (RGBA)
COLOR_AXIS_X: tuple[float, float, float, float] = (0.937, 0.267, 0.267, 1.0)              # #EF4444
COLOR_AXIS_Y: tuple[float, float, float, float] = (0.133, 0.773, 0.369, 1.0)              # #22C55E
COLOR_AXIS_Z: tuple[float, float, float, float] = (0.231, 0.510, 0.965, 1.0)              # #3B82F6
COLOR_AXIS_INFERENCE: tuple[float, float, float, float] = (0.925, 0.282, 0.600, 1.0)      # #EC4899
COLOR_GUIDE_LINE: tuple[float, float, float, float] = (0.392, 0.455, 0.545, 0.85)         # #64748B
COLOR_PREVIEW_LINE: tuple[float, float, float, float] = (0.95, 0.95, 0.98, 1.0)
COLOR_PREVIEW_FILL: tuple[float, float, float, float] = (0.231, 0.510, 0.965, 0.22)
COLOR_PRINT_VOLUME: tuple[float, float, float, float] = (0.35, 0.65, 0.95, 0.45)

# Inference timing & defaults
HOVER_DELAY_SEC: float = 0.25
DEFAULT_CIRCLE_SEGMENTS: int = 32
MIN_CIRCLE_SEGMENTS: int = 3
MAX_CIRCLE_SEGMENTS: int = 256
DEFAULT_BEVEL_SEGMENTS: int = 1
DEFAULT_FILLET_SEGMENTS: int = 4
MIN_BEVEL_SEGMENTS: int = 1
MAX_BEVEL_SEGMENTS: int = 32
DEFAULT_GRID_STEP_MM: float = 1.0
MAX_BVH_CANDIDATE_FACES: int = 64

# 3D modeling overlay colors (RGBA)
COLOR_LIMIT_WARNING: tuple[float, float, float, float] = (0.937, 0.267, 0.267, 1.0)
COLOR_BEVEL_EDGE: tuple[float, float, float, float] = (0.976, 0.451, 0.086, 1.0)

# 3D print diagnostics defaults & overlay colors (RF-07.2)
DEFAULT_MIN_WALL_MM: float = 0.8
DEFAULT_OVERHANG_ANGLE_DEG: float = 45.0
COLOR_DIAG_NON_MANIFOLD: tuple[float, float, float, float] = (1.0, 0.12, 0.12, 0.95)
COLOR_DIAG_INVERTED: tuple[float, float, float, float] = (0.78, 0.14, 0.88, 0.45)
COLOR_DIAG_THIN_WALL: tuple[float, float, float, float] = (0.96, 0.80, 0.08, 0.45)
COLOR_DIAG_OVERHANG: tuple[float, float, float, float] = (0.98, 0.45, 0.09, 0.45)

# Printer volume presets (dimensions in mm)
PRINTER_PRESETS: dict[str, tuple[str, tuple[float, float, float] | None]] = {
    "A1_MINI": ("Bambu A1 Mini (180x180x180 mm)", (180.0, 180.0, 180.0)),
    "ENDER3": ("Ender-3 (220x220x250 mm)", (220.0, 220.0, 250.0)),
    "BAMBU_256": ("Bambu X1/P1/A1 (256x256x256 mm)", (256.0, 256.0, 256.0)),
    "CUSTOM": ("Custom Dimensions", None),
}

# Custom property & naming keys
CIRCLES_PROP_KEY: str = "isosketch_circles"
SOLID_PREFIX: str = "IsoSolid_"
WORKSPACE_NAME: str = "IsoSketch"
