# SPDX-License-Identifier: GPL-3.0-or-later
"""Static compliance audit for Blender 4.5.17 LTS invariants (AGENTS.md / PRD)."""

from __future__ import annotations

import ast
import os
import re
import sys
import unittest

REPO_ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", ".."))
PKG_DIR = os.path.join(REPO_ROOT, "isosketch_3d")

ALLOWED_ROOT_MODULES = frozenset({
    "__future__",
    "collections",
    "dataclasses",
    "enum",
    "json",
    "math",
    "os",
    "re",
    "sys",
    "time",
    "typing",
    "zipfile",
    "xml",
    # Blender native APIs
    "bpy",
    "bmesh",
    "mathutils",
    "gpu",
    "gpu_extras",
    "blf",
    "bpy_extras",
})


def _iter_package_py_files() -> list[str]:
    files: list[str] = []
    for root, _dirs, filenames in os.walk(PKG_DIR):
        for fn in filenames:
            if fn.endswith(".py"):
                files.append(os.path.join(root, fn))
    return sorted(files)


class TestStaticCompliance(unittest.TestCase):
    def test_no_forbidden_apis_or_external_deps(self) -> None:
        for path in _iter_package_py_files():
            with open(path, "r", encoding="utf-8") as f:
                src = f.read()

            self.assertNotIn("line_width_set", src, f"Forbidden gpu.state.line_width_set in {path}")
            self.assertNotIn("export_mesh.stl", src, f"Forbidden legacy stl exporter in {path}")
            self.assertNotIn("bgl", re.findall(r"\b(?:import|from)\s+(bgl)\b", src), f"Forbidden bgl import in {path}")

            tree = ast.parse(src, filename=path)
            for node in ast.walk(tree):
                if isinstance(node, ast.Import):
                    for alias in node.names:
                        top = alias.name.split(".")[0]
                        self.assertIn(top, ALLOWED_ROOT_MODULES, f"Unexpected external import {top} in {path}")
                elif isinstance(node, ast.ImportFrom):
                    if node.level == 0 and node.module:
                        top = node.module.split(".")[0]
                        self.assertIn(top, ALLOWED_ROOT_MODULES, f"Unexpected external import {top} in {path}")

                # Check blf.size(fontid, size) uses 2 args (Blender 4.x signature)
                if (
                    isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                    and isinstance(node.func.value, ast.Name)
                    and node.func.value.id == "blf"
                    and node.func.attr == "size"
                ):
                    self.assertEqual(len(node.args), 2, f"blf.size must have 2 args in Blender 4.x ({path})")

    def test_manifest_fields(self) -> None:
        manifest_path = os.path.join(PKG_DIR, "blender_manifest.toml")
        self.assertTrue(os.path.isfile(manifest_path))
        with open(manifest_path, "r", encoding="utf-8") as f:
            content = f.read()
        for expected in (
            'schema_version = "1.0.0"',
            'id = "isosketch_3d"',
            'version = "1.0.0"',
            'type = "add-on"',
            'blender_version_min = "4.5.0"',
            'SPDX:GPL-3.0-or-later',
            "[permissions]",
        ):
            self.assertIn(expected, content)

    def test_mutating_operators_declare_undo(self) -> None:
        op_files = [
            os.path.join(PKG_DIR, "operators", "op_scene.py"),
            os.path.join(PKG_DIR, "operators", "op_draw_2d.py"),
            os.path.join(PKG_DIR, "operators", "op_model_3d.py"),
            os.path.join(PKG_DIR, "operators", "op_print3d.py"),
        ]
        for path in op_files:
            with open(path, "r", encoding="utf-8") as f:
                src = f.read()
            tree = ast.parse(src, filename=path)
            for node in tree.body:
                if isinstance(node, ast.ClassDef) and node.name.startswith("ISOSKETCH_OT_"):
                    # Non-mesh UI/view/read-only ops do not mutate geometry
                    if node.name in (
                        "ISOSKETCH_OT_set_view",
                        "ISOSKETCH_OT_create_workspace",
                        "ISOSKETCH_OT_run_diagnostics",
                        "ISOSKETCH_OT_export_print3d",
                    ):
                        continue
                    # Classes inheriting IsoSketchModalBase inherit bl_options = {"REGISTER", "UNDO"}
                    bases = [
                        b.id for b in node.bases if isinstance(b, ast.Name)
                    ]
                    if "IsoSketchModalBase" in bases:
                        continue
                    self.assertIn("UNDO", ast.get_source_segment(src, node) or "", f"Missing UNDO in {node.name}")


if __name__ == "__main__":
    unittest.main()
