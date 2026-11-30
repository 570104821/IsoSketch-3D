# SPDX-License-Identifier: GPL-3.0-or-later
"""Value Control Box (VCB) live numeric input parser and controller (PT-BR & EN)."""

from __future__ import annotations

import math
import re
from dataclasses import dataclass, field

from ..constants import MAX_CIRCLE_SEGMENTS, MIN_CIRCLE_SEGMENTS

_SEGMENTS_RE = re.compile(r"^\s*(\d+)\s*[sS]\s*$")
_LENGTH_RE = re.compile(r"^\s*([+-]?(?:\d+(?:[.,]\d*)?|[.,]\d+))\s*(mm|cm|m)?\s*$", re.IGNORECASE)

_UNIT_SCALE_TO_MM: dict[str, float] = {
    "": 1.0,
    "mm": 1.0,
    "cm": 10.0,
    "m": 1000.0,
}

_NUMPAD_DIGIT_MAP: dict[str, str] = {
    "NUMPAD_0": "0",
    "NUMPAD_1": "1",
    "NUMPAD_2": "2",
    "NUMPAD_3": "3",
    "NUMPAD_4": "4",
    "NUMPAD_5": "5",
    "NUMPAD_6": "6",
    "NUMPAD_7": "7",
    "NUMPAD_8": "8",
    "NUMPAD_9": "9",
    "NUMPAD_PERIOD": ".",
    "NUMPAD_MINUS": "-",
    "NUMPAD_PLUS": "+",
}

_ALLOWED_UNICODE_CHARS = frozenset("0123456789.,;-+sSmMcC")


@dataclass(frozen=True)
class ParsedVCB:
    """Result of parsing a VCB input string."""

    kind: str  # 'scalar' | 'pair' | 'segments' | 'invalid'
    values: tuple[float, ...] = ()
    segments: int | None = None
    raw: str = ""
    error: str = ""

    @property
    def is_valid(self) -> bool:
        return self.kind != "invalid"


@dataclass
class VCBState:
    """State snapshot used for HUD rendering and post-confirmation edits."""

    label: str = "Value"
    buffer: str = ""
    live_text: str = ""
    post_confirm_active: bool = False
    last_error: str = ""
    unit_suffix: str = "mm"


def parse_single_length(token: str) -> float | None:
    """Parse a single numeric length token (supports '.', ',', mm/cm/m) to millimeters."""
    if not token or not isinstance(token, str):
        return None
    match = _LENGTH_RE.match(token)
    if not match:
        return None
    num_str, unit = match.groups()
    normalized = num_str.replace(",", ".")
    try:
        value = float(normalized)
    except ValueError:
        return None
    if not math.isfinite(value):
        return None
    scale = _UNIT_SCALE_TO_MM.get((unit or "").lower(), 1.0)
    result = value * scale
    if not math.isfinite(result):
        return None
    return result


def parse_vcb_input(
    raw: str,
    expect_pair: bool = False,
    min_segments: int = MIN_CIRCLE_SEGMENTS,
    max_segments: int = MAX_CIRCLE_SEGMENTS,
) -> ParsedVCB:
    """Parse VCB user input in EN or PT-BR format.

    Supported formats:
    - Segments: '32s', '6S' -> kind='segments'
    - Pair with semicolon: '20;30', '20.5;30.2', '20,5;30,2' -> kind='pair'
    - Pair with comma (when expect_pair=True): '20,30', '40,25' -> kind='pair'
    - Scalar: '15', '12.5', '12,5', '-8', '2cm', '0.5m' -> kind='scalar'
    """
    text = (raw or "").strip()
    if not text:
        return ParsedVCB(kind="invalid", raw=raw or "", error="Empty input")

    seg_match = _SEGMENTS_RE.match(text)
    if seg_match:
        seg_count = int(seg_match.group(1))
        if seg_count < min_segments or seg_count > max_segments:
            return ParsedVCB(
                kind="invalid",
                raw=raw,
                error=f"Segments must be between {min_segments} and {max_segments}",
            )
        return ParsedVCB(kind="segments", segments=seg_count, raw=raw)

    if ";" in text:
        parts = text.split(";")
        if len(parts) != 2:
            return ParsedVCB(kind="invalid", raw=raw, error="Expected exactly two values")
        v1 = parse_single_length(parts[0])
        v2 = parse_single_length(parts[1])
        if v1 is None or v2 is None:
            return ParsedVCB(kind="invalid", raw=raw, error="Invalid numeric pair")
        return ParsedVCB(kind="pair", values=(v1, v2), raw=raw)

    if expect_pair and "," in text:
        parts = text.split(",")
        if len(parts) == 2:
            v1 = parse_single_length(parts[0])
            v2 = parse_single_length(parts[1])
            if v1 is not None and v2 is not None:
                return ParsedVCB(kind="pair", values=(v1, v2), raw=raw)
        return ParsedVCB(kind="invalid", raw=raw, error="Invalid comma-separated pair")

    scalar = parse_single_length(text)
    if scalar is not None:
        return ParsedVCB(kind="scalar", values=(scalar,), raw=raw)

    return ParsedVCB(kind="invalid", raw=raw, error="Unrecognized numeric format")


class VCBController:
    """Stateful VCB keyboard buffer controller for modal operators."""

    def __init__(
        self,
        label: str = "Length",
        expect_pair: bool = False,
        unit_suffix: str = "mm",
        min_segments: int = MIN_CIRCLE_SEGMENTS,
        max_segments: int = MAX_CIRCLE_SEGMENTS,
    ) -> None:
        self.expect_pair = expect_pair
        self.min_segments = int(min_segments)
        self.max_segments = int(max_segments)
        self.state = VCBState(label=label, unit_suffix=unit_suffix)
        self._history: list[str] = field(default_factory=list) if False else []

    @property
    def buffer(self) -> str:
        return self.state.buffer

    @property
    def has_input(self) -> bool:
        return len(self.state.buffer) > 0

    def set_label(self, label: str) -> None:
        self.state.label = label

    def set_live_text(self, text: str) -> None:
        self.state.live_text = text

    def clear_buffer(self) -> None:
        self.state.buffer = ""
        self.state.last_error = ""

    def handle_event(self, event_type: str, event_unicode: str = "", event_value: str = "PRESS") -> str:
        """Process a Blender-like keyboard event.

        Returns one of:
        - 'UPDATED': buffer modified
        - 'COMMIT': Enter / Return / Numpad Enter pressed with non-empty buffer
        - 'CLEARED_BUFFER': Esc cleared non-empty buffer
        - 'CANCEL_OP': Esc pressed when buffer was already empty
        - 'IGNORED': event not consumed by VCB
        """
        if event_value != "PRESS":
            return "IGNORED"

        if event_type == "ESC":
            if self.state.buffer:
                self.clear_buffer()
                return "CLEARED_BUFFER"
            return "CANCEL_OP"

        if event_type in ("RET", "NUMPAD_ENTER"):
            if self.state.buffer.strip():
                return "COMMIT"
            return "IGNORED"

        if event_type == "BACK_SPACE":
            if self.state.buffer:
                self.state.buffer = self.state.buffer[:-1]
                self.state.last_error = ""
                return "UPDATED"
            return "IGNORED"

        # Prefer unicode first (handles ABNT2, macOS, EN-US layouts consistently)
        if event_unicode and len(event_unicode) == 1 and event_unicode in _ALLOWED_UNICODE_CHARS:
            self.state.buffer += event_unicode
            self.state.last_error = ""
            return "UPDATED"

        # Fallback for numpad keys when unicode may be empty
        mapped = _NUMPAD_DIGIT_MAP.get(event_type)
        if mapped is not None:
            self.state.buffer += mapped
            self.state.last_error = ""
            return "UPDATED"

        # Fallback for standard main-keyboard digits/separators if unicode empty
        if event_type in ("ZERO", "ONE", "TWO", "THREE", "FOUR", "FIVE", "SIX", "SEVEN", "EIGHT", "NINE"):
            digit_map = {
                "ZERO": "0", "ONE": "1", "TWO": "2", "THREE": "3", "FOUR": "4",
                "FIVE": "5", "SIX": "6", "SEVEN": "7", "EIGHT": "8", "NINE": "9",
            }
            self.state.buffer += digit_map[event_type]
            self.state.last_error = ""
            return "UPDATED"

        if event_type == "PERIOD":
            self.state.buffer += "."
            self.state.last_error = ""
            return "UPDATED"
        if event_type == "COMMA":
            self.state.buffer += ","
            self.state.last_error = ""
            return "UPDATED"
        if event_type == "SEMI_COLON":
            self.state.buffer += ";"
            self.state.last_error = ""
            return "UPDATED"
        if event_type == "MINUS":
            self.state.buffer += "-"
            self.state.last_error = ""
            return "UPDATED"
        if event_type == "S":
            self.state.buffer += "s"
            self.state.last_error = ""
            return "UPDATED"

        return "IGNORED"

    def parse(self, expect_pair: bool | None = None) -> ParsedVCB:
        """Parse the current VCB buffer."""
        pair_mode = self.expect_pair if expect_pair is None else expect_pair
        parsed = parse_vcb_input(
            self.state.buffer,
            expect_pair=pair_mode,
            min_segments=self.min_segments,
            max_segments=self.max_segments,
        )
        if not parsed.is_valid:
            self.state.last_error = parsed.error
        else:
            self.state.last_error = ""
        return parsed

    def format_display(self) -> str:
        """Format the label and current value/buffer for the GPU HUD."""
        if self.state.buffer:
            return f"{self.state.label}: {self.state.buffer}"
        if self.state.live_text:
            return f"{self.state.label}: {self.state.live_text}"
        return f"{self.state.label}: --"
