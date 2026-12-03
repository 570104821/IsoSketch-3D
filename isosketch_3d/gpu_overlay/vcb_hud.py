# SPDX-License-Identifier: GPL-3.0-or-later
"""VCB HUD box and inference tooltip drawn in POST_PIXEL using blf + gpu."""

from __future__ import annotations

from .renderer import OverlayState, draw_polyline_2d, draw_rect_2d, get_ui_scale


def draw_instruction_2d(context, state: OverlayState) -> None:
    if not state.instruction:
        return
    import blf
    from bpy.app.translations import pgettext_iface

    scale = get_ui_scale(context)
    text = pgettext_iface(state.instruction)
    blf.size(0, int(round(12 * scale)))
    width, _ = blf.dimensions(0, text)
    padding = 8 * scale
    margin = 16 * scale
    y = 53 * scale
    available = context.region.width - 2 * margin
    if available <= 2 * padding:
        return
    draw_rect_2d(margin, y, min(width + 2 * padding, available), 24 * scale, (0.12, 0.13, 0.16, 0.88))
    blf.color(0, 0.96, 0.97, 0.99, 1.0)
    blf.clipping(0, margin, y, margin + available - padding, y + 24 * scale)
    blf.enable(0, blf.CLIPPING)
    try:
        blf.position(0, margin + padding, y + 7 * scale, 0)
        blf.draw(0, text)
    finally:
        blf.disable(0, blf.CLIPPING)


def draw_vcb_hud_2d(context, state: OverlayState) -> None:
    """Draw compact Value Control Box in the bottom-right corner of the 3D viewport."""
    if not state.vcb_text:
        return
    import blf
    from bpy.app.translations import pgettext_iface

    region = getattr(context, "region", None)
    if region is None:
        return

    ui_scale = get_ui_scale(context)
    font_id = 0
    font_size = int(round(13 * ui_scale))
    blf.size(font_id, font_size)

    label, separator, value = state.vcb_text.partition(": ")
    display_text = f"{pgettext_iface(label)}{separator}{value}"
    if state.vcb_error:
        display_text = f"{display_text}  [{pgettext_iface(state.vcb_error)}]"

    text_w, text_h = blf.dimensions(font_id, display_text)
    pad_x = 12.0 * ui_scale
    pad_y = 8.0 * ui_scale
    box_w = max(180.0 * ui_scale, text_w + pad_x * 2.0)
    box_h = max(28.0 * ui_scale, text_h + pad_y * 2.0)

    margin = 16.0 * ui_scale
    x0 = max(margin, float(region.width) - box_w - margin)
    y0 = margin

    bg_color = (0.12, 0.13, 0.16, 0.88) if not state.vcb_error else (0.35, 0.10, 0.10, 0.90)
    border_color = (0.35, 0.65, 0.95, 0.95) if not state.vcb_error else (0.95, 0.30, 0.30, 0.95)

    draw_rect_2d(x0, y0, box_w, box_h, bg_color)
    draw_polyline_2d(
        [(x0, y0), (x0 + box_w, y0), (x0 + box_w, y0 + box_h), (x0, y0 + box_h)],
        color=border_color,
        line_width=1.4,
        region=region,
        ui_scale=1.0,
        closed=True,
    )

    blf.color(font_id, 0.96, 0.97, 0.99, 1.0)
    blf.position(font_id, x0 + pad_x, y0 + pad_y, 0.0)
    blf.draw(font_id, display_text)


def draw_tooltip_2d(context, state: OverlayState) -> None:
    """Draw a discrete snap/inference tooltip next to the cursor."""
    if not state.tooltip_text:
        return
    import blf
    from bpy.app.translations import pgettext_iface

    region = getattr(context, "region", None)
    if region is None:
        return

    ui_scale = get_ui_scale(context)
    font_id = 0
    blf.size(font_id, int(round(11 * ui_scale)))
    tooltip = pgettext_iface(state.tooltip_text)
    text_w, text_h = blf.dimensions(font_id, tooltip)

    mx, my = state.mouse_xy
    offset_x = 16.0 * ui_scale
    offset_y = 18.0 * ui_scale
    pad_x = 6.0 * ui_scale
    pad_y = 4.0 * ui_scale

    bx = min(float(region.width) - text_w - pad_x * 2.0 - 8.0, mx + offset_x)
    by = min(float(region.height) - text_h - pad_y * 2.0 - 8.0, my + offset_y)

    draw_rect_2d(bx, by, text_w + pad_x * 2.0, text_h + pad_y * 2.0, (0.08, 0.09, 0.11, 0.80))
    blf.color(font_id, 0.95, 0.96, 0.98, 1.0)
    blf.position(font_id, bx + pad_x, by + pad_y, 0.0)
    blf.draw(font_id, tooltip)
