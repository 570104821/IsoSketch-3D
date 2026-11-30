# SPDX-License-Identifier: GPL-3.0-or-later
"""3D print diagnostics and calibrated 1:1 millimeter STL/3MF exporters."""

from __future__ import annotations

from .diagnostics import (
    DiagnosticsReport,
    analyze_object_diagnostics,
    compute_overhang_angle_deg,
    is_overhang_face,
    scale_to_millimeters,
)
from .export_3mf import (
    Mesh3MFEntry,
    export_3mf_1to1,
    parse_3mf_package,
    write_3mf_package,
)
from .export_stl import collect_exportable_objects, export_stl_1to1

__all__ = [
    "DiagnosticsReport",
    "Mesh3MFEntry",
    "analyze_object_diagnostics",
    "collect_exportable_objects",
    "compute_overhang_angle_deg",
    "export_3mf_1to1",
    "export_stl_1to1",
    "is_overhang_face",
    "parse_3mf_package",
    "scale_to_millimeters",
    "write_3mf_package",
]
