# SPDX-License-Identifier: GPL-3.0-or-later
"""Pure-Python 3MF exporter (zipfile + XML) calibrated 1:1 in millimeters (RF-07.4)."""

from __future__ import annotations

from dataclasses import dataclass
import os
import xml.etree.ElementTree as ET
import zipfile

from .diagnostics import scale_to_millimeters
from .export_stl import collect_exportable_objects

_NS_CONTENT_TYPES = "http://schemas.openxmlformats.org/package/2006/content-types"
_NS_RELS = "http://schemas.openxmlformats.org/package/2006/relationships"
_REL_3DMODEL = "http://schemas.microsoft.com/3dmanufacturing/2013/01/3dmodel"
_NS_3MF = "http://schemas.microsoft.com/3dmanufacturing/core/2015/02"


@dataclass
class Mesh3MFEntry:
    """Triangulated mesh payload in millimeter coordinates for a 3MF <object>."""

    name: str
    vertices_mm: list[tuple[float, float, float]]
    triangles: list[tuple[int, int, int]]


def _xml_bytes(root: ET.Element) -> bytes:
    return ET.tostring(root, encoding="utf-8", xml_declaration=True)


def _build_content_types_xml() -> bytes:
    root = ET.Element("Types", {"xmlns": _NS_CONTENT_TYPES})
    ET.SubElement(
        root,
        "Default",
        {"Extension": "rels", "ContentType": "application/vnd.openxmlformats-package.relationships+xml"},
    )
    ET.SubElement(
        root,
        "Default",
        {"Extension": "model", "ContentType": "application/vnd.ms-package.3dmanufacturing-3dmodel+xml"},
    )
    return _xml_bytes(root)


def _build_rels_xml() -> bytes:
    root = ET.Element("Relationships", {"xmlns": _NS_RELS})
    ET.SubElement(
        root,
        "Relationship",
        {"Target": "/3D/3dmodel.model", "Id": "rel0", "Type": _REL_3DMODEL},
    )
    return _xml_bytes(root)


def _build_model_xml(entries: list[Mesh3MFEntry], application: str) -> bytes:
    model = ET.Element(
        "model",
        {
            "unit": "millimeter",
            "xml:lang": "en-US",
            "xmlns": _NS_3MF,
        },
    )
    meta = ET.SubElement(model, "metadata", {"name": "Application"})
    meta.text = application

    resources = ET.SubElement(model, "resources")
    build = ET.SubElement(model, "build")

    for idx, entry in enumerate(entries, start=1):
        obj_id = str(idx)
        obj_el = ET.SubElement(
            resources,
            "object",
            {"id": obj_id, "name": entry.name, "type": "model"},
        )
        mesh_el = ET.SubElement(obj_el, "mesh")
        verts_el = ET.SubElement(mesh_el, "vertices")
        for x, y, z in entry.vertices_mm:
            ET.SubElement(
                verts_el,
                "vertex",
                {"x": f"{x:.6f}", "y": f"{y:.6f}", "z": f"{z:.6f}"},
            )
        tris_el = ET.SubElement(mesh_el, "triangles")
        for v1, v2, v3 in entry.triangles:
            ET.SubElement(
                tris_el,
                "triangle",
                {"v1": str(v1), "v2": str(v2), "v3": str(v3)},
            )
        ET.SubElement(build, "item", {"objectid": obj_id})

    return _xml_bytes(model)


def write_3mf_package(
    filepath: str,
    entries: list[Mesh3MFEntry],
    application: str = "IsoSketch 3D 1.0.0",
) -> dict[str, object]:
    """Write a valid 3MF ZIP archive with unit='millimeter' and separate <object>/<item> solids."""
    if not entries:
        raise ValueError("Cannot write 3MF package without mesh entries")

    target_path = os.path.abspath(filepath)
    if not target_path.lower().endswith(".3mf"):
        target_path = f"{target_path}.3mf"
    parent = os.path.dirname(target_path)
    if parent:
        os.makedirs(parent, exist_ok=True)

    content_types = _build_content_types_xml()
    rels = _build_rels_xml()
    model_xml = _build_model_xml(entries, application=application)

    with zipfile.ZipFile(target_path, mode="w", compression=zipfile.ZIP_DEFLATED) as zf:
        zf.writestr("[Content_Types].xml", content_types)
        zf.writestr("_rels/.rels", rels)
        zf.writestr("3D/3dmodel.model", model_xml)

    total_tris = sum(len(e.triangles) for e in entries)
    return {
        "filepath": target_path,
        "object_count": len(entries),
        "objects": [e.name for e in entries],
        "total_triangles": total_tris,
    }


def parse_3mf_package(filepath: str) -> dict[str, object]:
    """Parse and validate a 3MF ZIP archive for testing and verification."""
    with zipfile.ZipFile(filepath, mode="r") as zf:
        names = set(zf.namelist())
        required = {"[Content_Types].xml", "_rels/.rels", "3D/3dmodel.model"}
        missing = required - names
        if missing:
            raise ValueError(f"Missing 3MF archive entries: {sorted(missing)}")

        model_bytes = zf.read("3D/3dmodel.model")
        ct_bytes = zf.read("[Content_Types].xml")
        rels_bytes = zf.read("_rels/.rels")

    ET.fromstring(ct_bytes)
    ET.fromstring(rels_bytes)
    root = ET.fromstring(model_bytes)

    ns = {"m": _NS_3MF}
    unit = root.attrib.get("unit", "")
    objects_info = []
    for obj_el in root.findall("./m:resources/m:object", ns):
        verts = [
            (
                float(v.attrib["x"]),
                float(v.attrib["y"]),
                float(v.attrib["z"]),
            )
            for v in obj_el.findall("./m:mesh/m:vertices/m:vertex", ns)
        ]
        tris = [
            (
                int(t.attrib["v1"]),
                int(t.attrib["v2"]),
                int(t.attrib["v3"]),
            )
            for t in obj_el.findall("./m:mesh/m:triangles/m:triangle", ns)
        ]
        if verts:
            xs = [p[0] for p in verts]
            ys = [p[1] for p in verts]
            zs = [p[2] for p in verts]
            bbox_mm = (
                max(xs) - min(xs),
                max(ys) - min(ys),
                max(zs) - min(zs),
            )
        else:
            bbox_mm = (0.0, 0.0, 0.0)
        objects_info.append({
            "id": obj_el.attrib.get("id", ""),
            "name": obj_el.attrib.get("name", ""),
            "type": obj_el.attrib.get("type", ""),
            "vertices": verts,
            "triangles": tris,
            "bbox_mm": bbox_mm,
        })

    build_items = [
        item.attrib.get("objectid", "")
        for item in root.findall("./m:build/m:item", ns)
    ]

    return {
        "unit": unit,
        "objects": objects_info,
        "build_items": build_items,
    }


def extract_3mf_entries(context, objects: list, scale_to_mm: float) -> list[Mesh3MFEntry]:
    """Evaluate objects, triangulate copies in BMesh, and transform vertices to world millimeters."""
    import bmesh

    depsgraph = context.evaluated_depsgraph_get()
    entries: list[Mesh3MFEntry] = []

    for obj in objects:
        eval_obj = obj.evaluated_get(depsgraph)
        eval_mesh = eval_obj.to_mesh()
        if eval_mesh is None:
            continue
        bm = bmesh.new()
        try:
            bm.from_mesh(eval_mesh)
            if len(bm.faces) == 0:
                continue
            bmesh.ops.triangulate(bm, faces=list(bm.faces))
            bm.verts.ensure_lookup_table()
            bm.verts.index_update()

            mw = obj.matrix_world
            neg_det = mw.determinant() < 0.0
            verts_mm = []
            for v in bm.verts:
                co_mm = (mw @ v.co) * float(scale_to_mm)
                verts_mm.append((float(co_mm.x), float(co_mm.y), float(co_mm.z)))

            triangles = []
            for face in bm.faces:
                if not face.is_valid or len(face.verts) < 3:
                    continue
                i0 = face.verts[0].index
                i1 = face.verts[1].index
                i2 = face.verts[2].index
                if neg_det:
                    triangles.append((i0, i2, i1))
                else:
                    triangles.append((i0, i1, i2))

            if verts_mm and triangles:
                entries.append(Mesh3MFEntry(name=obj.name, vertices_mm=verts_mm, triangles=triangles))
        finally:
            bm.free()
            eval_obj.to_mesh_clear()

    return entries


def export_3mf_1to1(context, filepath: str, scope: str = "SELECTED") -> dict[str, object]:
    """Export exportable solid objects to a 1:1 millimeter 3MF archive."""
    objects = collect_exportable_objects(context, scope=scope)
    if not objects:
        raise ValueError("No exportable solid mesh objects found for 3MF export")

    scale_to_mm = scale_to_millimeters(context.scene.unit_settings.scale_length)
    entries = extract_3mf_entries(context, objects, scale_to_mm=scale_to_mm)
    if not entries:
        raise ValueError("No triangulated geometry produced for 3MF export")

    info = write_3mf_package(filepath, entries)
    info["scale_to_mm"] = scale_to_mm
    return info
