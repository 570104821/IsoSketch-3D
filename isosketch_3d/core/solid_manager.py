# SPDX-License-Identifier: GPL-3.0-or-later
"""Unified Object/Edit Mode solid management, isolation, smart selection, and guides (RF-02)."""

from __future__ import annotations

from collections import deque

from ..constants import SOLID_PREFIX


def next_solid_name(bpy_data, prefix: str = SOLID_PREFIX) -> str:
    """Return a unique solid object name such as IsoSolid_01, IsoSolid_02, ..."""
    idx = 1
    while True:
        candidate = f"{prefix}{idx:02d}"
        if candidate not in bpy_data.objects:
            return candidate
        idx += 1


def create_new_solid(context, name_prefix: str = SOLID_PREFIX):
    """Create a new empty Mesh object at world origin with unit scale and make it active."""
    import bpy

    name = next_solid_name(bpy.data, prefix=name_prefix)
    mesh = bpy.data.meshes.new(name)
    obj = bpy.data.objects.new(name, mesh)
    obj.location = (0.0, 0.0, 0.0)
    obj.scale = (1.0, 1.0, 1.0)

    collection = getattr(context, "collection", None) or context.scene.collection
    collection.objects.link(obj)

    # Deselect previous objects and make new solid active
    for other in list(getattr(context, "selected_objects", [])):
        try:
            other.select_set(False)
        except Exception:
            pass

    obj.select_set(True)
    if getattr(context, "view_layer", None) is not None:
        context.view_layer.objects.active = obj
    return obj


def ensure_target_solid(context, hit_obj=None, force_new: bool = False):
    """Resolve or create the target Mesh object for a drawing operation (RF-02.1 / RF-02.2)."""
    scene = context.scene
    props = getattr(scene, "isosketch", None)
    auto_new = bool(getattr(props, "auto_new_solid", False)) if props is not None else False

    if force_new or auto_new:
        return create_new_solid(context)

    if hit_obj is not None and getattr(hit_obj, "type", None) == "MESH":
        if getattr(context, "view_layer", None) is not None:
            context.view_layer.objects.active = hit_obj
            hit_obj.select_set(True)
        return hit_obj

    active = getattr(context, "active_object", None)
    if active is not None and getattr(active, "type", None) == "MESH":
        return active

    return create_new_solid(context)


def open_bmesh(obj) -> tuple[object, bool]:
    """Open a BMesh for obj transparently whether in Object Mode or Edit Mode."""
    import bmesh

    if obj is None or obj.type != "MESH":
        raise ValueError("Target object must be a MESH")

    if obj.mode == "EDIT":
        bm = bmesh.from_edit_mesh(obj.data)
        return (bm, True)

    bm = bmesh.new()
    bm.from_mesh(obj.data)
    return (bm, False)


def commit_bmesh(obj, bm, is_edit_mode: bool) -> None:
    """Commit BMesh edits back to obj and free temporary BMesh if in Object Mode."""
    import bmesh

    if is_edit_mode:
        bmesh.update_edit_mesh(obj.data, loop_triangles=True, destructive=True)
        return

    bm.to_mesh(obj.data)
    bm.free()
    obj.data.update()


def smart_select_mesh(
    obj,
    click_count: int,
    face_index: int = -1,
    edge_index: int = -1,
) -> dict[str, int]:
    """SketchUp-style 1/2/3-click smart selection on obj (RF-02.3).

    - 1 click: select target face or edge.
    - 2 clicks: select target face + all perimeter edges & vertices.
    - 3 clicks: select entire connected shell (linked faces, edges, vertices).
    """
    bm, is_edit = open_bmesh(obj)
    bm.verts.ensure_lookup_table()
    bm.edges.ensure_lookup_table()
    bm.faces.ensure_lookup_table()

    # Clear existing selection
    bm.select_history.clear()
    bm.faces.active = None
    for f in bm.faces:
        f.select = False
    for e in bm.edges:
        e.select = False
    for v in bm.verts:
        v.select = False

    selected_faces = 0
    selected_edges = 0
    selected_verts = 0

    target_face = (
        bm.faces[face_index]
        if 0 <= face_index < len(bm.faces) and bm.faces[face_index].is_valid
        else None
    )
    target_edge = (
        bm.edges[edge_index]
        if 0 <= edge_index < len(bm.edges) and bm.edges[edge_index].is_valid
        else None
    )

    clicks = max(1, min(3, int(click_count)))

    if clicks == 1:
        if target_face is not None:
            target_face.select_set(True)
            bm.faces.active = target_face
            selected_faces = 1
        elif target_edge is not None:
            target_edge.select_set(True)
            selected_edges = 1
    elif clicks == 2:
        if target_face is not None:
            target_face.select = True
            bm.faces.active = target_face
            selected_faces = 1
            for e in target_face.edges:
                e.select = True
                selected_edges += 1
            for v in target_face.verts:
                v.select = True
                selected_verts += 1
        elif target_edge is not None:
            target_edge.select = True
            selected_edges = 1
            for v in target_edge.verts:
                v.select = True
                selected_verts += 1
    else:
        # 3 clicks: full connected island (linked shell) via BFS
        seed_verts = []
        if target_face is not None:
            seed_verts = list(target_face.verts)
            bm.faces.active = target_face
        elif target_edge is not None:
            seed_verts = list(target_edge.verts)

        visited_v = set(seed_verts)
        queue = deque(seed_verts)
        while queue:
            v = queue.popleft()
            for e in v.link_edges:
                for ov in e.verts:
                    if ov not in visited_v:
                        visited_v.add(ov)
                        queue.append(ov)

        for v in visited_v:
            v.select = True
        selected_verts = len(visited_v)

        visited_e = {e for v in visited_v for e in v.link_edges}
        for e in visited_e:
            e.select = True
        selected_edges = len(visited_e)

        visited_f = {f for v in visited_v for f in v.link_faces}
        for f in visited_f:
            f.select = True
        selected_faces = len(visited_f)

    bm.select_flush_mode()
    commit_bmesh(obj, bm, is_edit)
    return {
        "faces": selected_faces,
        "edges": selected_edges,
        "verts": selected_verts,
    }


def add_guide_line(
    scene,
    p1: tuple[float, float, float],
    p2: tuple[float, float, float],
    is_infinite: bool = True,
) -> int:
    """Append a non-exportable tape guide line to scene.isosketch.guides."""
    props = getattr(scene, "isosketch", None)
    if props is None:
        return 0
    item = props.guides.add()
    item.p1 = (float(p1[0]), float(p1[1]), float(p1[2]))
    item.p2 = (float(p2[0]), float(p2[1]), float(p2[2]))
    item.is_infinite = bool(is_infinite)
    return len(props.guides)


def get_guides(scene) -> list[tuple[tuple[float, float, float], tuple[float, float, float], bool]]:
    """Return list of (p1, p2, is_infinite) guides on scene."""
    props = getattr(scene, "isosketch", None)
    if props is None:
        return []
    return [(tuple(g.p1), tuple(g.p2), bool(g.is_infinite)) for g in props.guides]


def clear_guides(scene) -> int:
    """Remove all tape-measure guide lines from scene and return removed count."""
    props = getattr(scene, "isosketch", None)
    if props is None:
        return 0
    count = len(props.guides)
    props.guides.clear()
    return count
