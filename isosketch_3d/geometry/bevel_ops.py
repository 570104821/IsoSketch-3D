# SPDX-License-Identifier: GPL-3.0-or-later
"""Safe 45-degree Chamfer and rounded Fillet (Bevel) BMesh kernel for 3D printing (RF-06.2)."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from ..constants import (
    DEFAULT_BEVEL_SEGMENTS,
    EPSILON_DIST,
    MAX_BEVEL_SEGMENTS,
    MIN_BEVEL_SEGMENTS,
)
from .manifold_guard import sanitize_bmesh


@dataclass
class BevelResult:
    """Result metadata and manifold status returned after beveling."""

    requested_offset: float
    actual_offset: float
    segments: int
    is_chamfer: bool
    clamped: bool = False
    beveled_edge_count: int = 0
    created_faces: list = field(default_factory=list)
    manifold_status: dict = field(default_factory=dict)


def filter_bevelable_edges(edges: list) -> list:
    """Filter valid 2-face non-coplanar edges (ignores coplanar bridge edges and boundaries)."""
    filtered: list = []
    seen = set()
    for edge in edges:
        if edge is None or not edge.is_valid or edge in seen:
            continue
        seen.add(edge)
        if len(edge.link_faces) != 2:
            continue
        f0, f1 = edge.link_faces[0], edge.link_faces[1]
        if not f0.is_valid or not f1.is_valid:
            continue
        f0.normal_update()
        f1.normal_update()
        if float(f0.normal.normalized().dot(f1.normal.normalized())) < 1.0 - 1e-3:
            filtered.append(edge)
    return filtered


def collect_face_bevel_edges(face, include_coplanar_region: bool = False) -> list:
    """Collect bevelable 3D perimeter edges of face (or its entire coplanar face region)."""
    if face is None or not face.is_valid:
        return []
    if not include_coplanar_region:
        return filter_bevelable_edges(list(face.edges))

    face.normal_update()
    ref_n = face.normal.normalized()
    visited = {face}
    queue = deque([face])
    region_faces: list = []

    while queue:
        curr = queue.popleft()
        region_faces.append(curr)
        for edge in curr.edges:
            if not edge.is_valid:
                continue
            for other in edge.link_faces:
                if other in visited or not other.is_valid:
                    continue
                other.normal_update()
                if float(other.normal.normalized().dot(ref_n)) > 1.0 - 1e-3:
                    visited.add(other)
                    queue.append(other)

    candidate_edges = [e for f in region_faces for e in f.edges]
    return filter_bevelable_edges(candidate_edges)


def estimate_max_safe_bevel_offset(edges: list) -> float:
    """Estimate maximum safe bevel offset before edge collisions occur."""
    target_set = set(edges)
    if not target_set:
        return 0.0

    min_limit = float("inf")
    for edge in target_set:
        if not edge.is_valid:
            continue
        # Adjacent non-target edges connected to endpoints constrain slide distance
        for v in edge.verts:
            for adj in v.link_edges:
                if not adj.is_valid or adj in target_set:
                    continue
                elen = float(adj.calc_length())
                if elen <= EPSILON_DIST:
                    continue
                other_v = adj.other_vert(v)
                both_ends_beveled = any(e in target_set for e in other_v.link_edges)
                cap = 0.5 * elen if both_ends_beveled else elen
                if cap < min_limit:
                    min_limit = cap
        # Also cap by half length of the target edge if incident faces shrink it
        t_len = float(edge.calc_length())
        if t_len > EPSILON_DIST and 0.5 * t_len < min_limit:
            # Only tighter if adjacent edges at both ends are also beveled
            v0_has_other = any(e in target_set and e != edge for e in edge.verts[0].link_edges)
            v1_has_other = any(e in target_set and e != edge for e in edge.verts[1].link_edges)
            if v0_has_other and v1_has_other:
                min_limit = min(min_limit, 0.5 * t_len)

    return min_limit if min_limit < float("inf") else 0.0


def _measure_bevel_actual_offset(created_faces: list, segments: int) -> float | None:
    """Estimate effective perpendicular leg offset from newly created bevel quad faces."""
    if not created_faces:
        return None
    widths: list[float] = []
    for f in created_faces:
        if not f.is_valid or len(f.edges) < 3:
            continue
        lengths = sorted(float(e.calc_length()) for e in f.edges if e.is_valid)
        if lengths and lengths[0] > EPSILON_DIST:
            widths.append(lengths[0])
    if not widths:
        return None
    # For 45-deg chamfer (segments == 1), bevel face width w_chamfer = offset * sqrt(2) -> offset = w / sqrt(2)
    min_w = min(widths)
    if segments == 1:
        return min_w / 1.4142135623730951
    # Multi-segment fillet divides arc into `segments` strips
    return min_w * segments / 1.4142135623730951


def bevel_edges(
    bm,
    edges: list,
    offset: float,
    segments: int = DEFAULT_BEVEL_SEGMENTS,
    profile: float = 0.5,
    clamp_overlap: bool = True,
    sanitize: bool = True,
) -> BevelResult:
    """Apply a safe 45-degree chamfer (segments=1) or rounded fillet (segments>=2) to edges."""
    import bmesh

    req_offset = abs(float(offset))
    if req_offset <= EPSILON_DIST:
        raise ValueError("Bevel offset must be larger than EPSILON_DIST")

    segs = max(MIN_BEVEL_SEGMENTS, min(MAX_BEVEL_SEGMENTS, int(segments)))
    target_edges = filter_bevelable_edges(edges)
    if not target_edges:
        raise ValueError("No bevelable 3D edges selected")

    est_limit = estimate_max_safe_bevel_offset(target_edges)

    res = bmesh.ops.bevel(
        bm,
        geom=target_edges,
        offset=req_offset,
        offset_type="OFFSET",
        profile_type="SUPERELLIPSE",
        segments=segs,
        profile=float(profile),
        affect="EDGES",
        clamp_overlap=bool(clamp_overlap),
        material=-1,
        loop_slide=True,
    )

    raw_faces = [f for f in res.get("faces", []) if f.is_valid]
    measured = _measure_bevel_actual_offset(raw_faces, segs)

    clamped = False
    actual_offset = req_offset
    if clamp_overlap and est_limit > 0.0 and req_offset > est_limit + 1e-4:
        clamped = True
        actual_offset = est_limit
    elif measured is not None and measured < req_offset * 0.92:
        clamped = True
        actual_offset = measured

    status = (
        sanitize_bmesh(bm, preserve_open_wires=False, recalc_normals_if_closed=True)
        if sanitize
        else {}
    )
    created_faces = [f for f in raw_faces if f.is_valid]

    return BevelResult(
        requested_offset=req_offset,
        actual_offset=actual_offset,
        segments=segs,
        is_chamfer=(segs == 1),
        clamped=clamped,
        beveled_edge_count=len(target_edges),
        created_faces=created_faces,
        manifold_status=status,
    )


def bevel_face_perimeter(
    bm,
    face,
    offset: float,
    segments: int = DEFAULT_BEVEL_SEGMENTS,
    include_coplanar_region: bool = False,
    clamp_overlap: bool = True,
    sanitize: bool = True,
) -> BevelResult:
    """Bevel all 3D perimeter edges of face (or its entire coplanar region)."""
    edges = collect_face_bevel_edges(face, include_coplanar_region=include_coplanar_region)
    return bevel_edges(
        bm,
        edges,
        offset=offset,
        segments=segments,
        clamp_overlap=clamp_overlap,
        sanitize=sanitize,
    )
