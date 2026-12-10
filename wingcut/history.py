"""Undo stack for the wing form.

A scroll or a held spinner is one step: the value before that burst, then the
value when the burst stops. Opening another project is one step too.
"""

from __future__ import annotations

from pathlib import Path

# key, label, unit. Foam width is derived while "fit block" is on.
FIELDS: tuple[tuple[str, str, str], ...] = (
    ("project_path", "Project", ""),
    ("source", "Source", ""),
    ("naca", "NACA", ""),
    ("dat_path", "Airfoil file", ""),
    ("points", "Points", ""),
    ("side", "Side", ""),
    ("root_chord", "Root chord", "mm"),
    ("tip_chord", "Tip chord", "mm"),
    ("span", "Span", "mm"),
    ("washout", "Washout", "°"),
    ("root_thick", "Root extra thickness", "%"),
    ("tip_thick", "Tip extra thickness", "%"),
    ("mode", "Job", ""),
    ("kerf", "Kerf", "mm"),
    ("front_gap", "Front gap", "mm"),
    ("te_margin", "Back land", "mm"),
    ("le_margin", "Front foam", "mm"),
    ("foam_height", "Block height", "mm"),
    ("foam_width", "Block width", "mm"),
    ("auto_width", "Fit block", ""),
    ("tower", "Tower separation", "mm"),
    ("root_offset", "Root offset", "mm"),
    ("feed", "Feed", "mm/min"),
    ("warmup", "Wire warmup", "s"),
)

_MODES = {"core": "whole core", "top": "top mold", "bottom": "bottom mold"}


class EditHistory:
    def __init__(self, limit: int = 40):
        self.limit = limit
        self.past: list[dict] = []
        self.future: list[dict] = []
        self.baseline: dict | None = None
        self.pending: dict | None = None

    def reset(self, state: dict) -> None:
        self.past.clear()
        self.future.clear()
        self.baseline = state
        self.pending = None

    def note(self) -> None:
        """Remember the form as it was when this burst of edits began."""
        if self.baseline is not None and self.pending is None:
            self.pending = dict(self.baseline)

    def commit(self, current: dict) -> bool:
        before = self.pending
        self.pending = None
        if before is None or not changes(before, current):
            self.baseline = current
            return False
        self._push(before)
        self.future.clear()
        self.baseline = current
        return True

    def replace(self, before: dict, after: dict) -> bool:
        """One step for a whole new form, such as opening a project."""
        self.pending = None
        if not changes(before, after):
            self.baseline = after
            return False
        self._push(before)
        self.future.clear()
        self.baseline = after
        return True

    def undo(self, current: dict) -> dict | None:
        if self.pending is not None:
            before = self.pending
            self.pending = None
            if not changes(before, current):
                return self.undo(current)
            self.future.append(current)
            self.baseline = before
            return before
        if not self.past:
            return None
        self.future.append(current)
        state = self.past.pop()
        self.baseline = state
        return state

    def redo(self, current: dict) -> dict | None:
        if self.pending is not None:
            self.commit(current)
            current = self.baseline if self.baseline is not None else current
        if not self.future:
            return None
        self._push(current)
        state = self.future.pop()
        self.baseline = state
        return state

    def undo_pair(self, current: dict) -> tuple[dict, dict] | None:
        """The form Undo would restore, and the form it would leave."""
        if self.pending is not None and changes(self.pending, current):
            return self.pending, current
        if self.past:
            return self.past[-1], current
        return None

    def redo_pair(self, current: dict) -> tuple[dict, dict] | None:
        if self.pending is not None and changes(self.pending, current):
            return None
        if not self.future:
            return None
        return current, self.future[-1]

    def _push(self, state: dict) -> None:
        self.past.append(state)
        del self.past[:-self.limit]


def changes(before: dict | None, after: dict | None) -> list[tuple[str, str, object, object]]:
    """Fields that differ, as (key, label, value before, value after)."""
    if not before or not after:
        return []
    skip_width = bool(before.get("auto_width") and after.get("auto_width"))
    found = []
    for key, label, _unit in FIELDS:
        if key == "foam_width" and skip_width:
            continue
        if not _equal(before.get(key), after.get(key)):
            found.append((key, label, before.get(key), after.get(key)))
    return found


def restored_text(before: dict, after: dict) -> str:
    """Say which value came back. ``before`` is the restored form."""
    found = changes(before, after)
    if not found:
        return ""
    if len(found) == 1:
        key, label, old, _new = found[0]
        return f"{label} is {_shown(key, old)} again."
    names = [label.lower() for _key, label, _old, _new in found[:3]]
    if len(found) > 3:
        names.append(f"{len(found) - 3} more")
    if len(names) == 2:
        joined = f"{names[0]} and {names[1]}"
    else:
        joined = ", ".join(names[:-1]) + f", and {names[-1]}"
    return f"Restored {joined}."


def undo_title(before: dict, after: dict) -> str:
    found = changes(before, after)
    if len(found) == 1:
        return f"Undo {found[0][1]}"
    return "Undo"


def redo_title(current: dict, restored: dict) -> str:
    found = changes(current, restored)
    if len(found) == 1:
        return f"Redo {found[0][1]}"
    return "Redo"


def _shown(key: str, value) -> str:
    unit = next((item[2] for item in FIELDS if item[0] == key), "")
    text = _format(key, value)
    return f"{text} {unit}".strip()


def _format(key: str, value) -> str:
    if key == "project_path":
        return Path(str(value)).stem if value else "unsaved"
    if key == "source":
        return "NACA" if value == "naca" else "an airfoil file"
    if key == "side":
        return "left" if value == "left" else "right"
    if key == "mode":
        return _MODES.get(value, str(value))
    if key == "auto_width":
        return "on" if value else "off"
    if key == "dat_path":
        return Path(str(value)).name or "cleared"
    if isinstance(value, float):
        return f"{value:.2f}".rstrip("0").rstrip(".")
    return str(value)


def _equal(left, right) -> bool:
    if isinstance(left, float) or isinstance(right, float):
        try:
            return abs(float(left) - float(right)) < 1e-6
        except (TypeError, ValueError):
            return False
    return left == right
