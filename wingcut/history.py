"""Undo stack for the wing form.

A scroll or a held spinner is one step: the value before that burst, then the
value when the burst stops. Opening another project is one step too.
"""

from __future__ import annotations

from dataclasses import dataclass, replace
from pathlib import Path

from .model import JobSpec
from .projects import ProjectDocument

# Attribute, label, unit. JobSpec names, plus the fit flag and the open file.
# Foam width is derived while "fit block" is on.
LABELS: tuple[tuple[str, str, str], ...] = (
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
    ("tip_shift", "Tip shift", "mm"),
    ("root_thickness_pct", "Root extra thickness", "%"),
    ("tip_thickness_pct", "Tip extra thickness", "%"),
    ("mode", "Job", ""),
    ("kerf", "Kerf", "mm"),
    ("front_gap", "Front gap", "mm"),
    ("te_margin", "Back land", "mm"),
    ("le_margin", "Front foam", "mm"),
    ("foam_height", "Block height", "mm"),
    ("foam_width", "Block width", "mm"),
    ("auto_width", "Fit block", ""),
    ("tower_separation", "Tower separation", "mm"),
    ("root_offset", "Root offset", "mm"),
    ("feed", "Feed", "mm/min"),
    ("warmup_s", "Wire warmup", "s"),
)

_MODES = {"core": "whole core", "top": "top mold", "bottom": "bottom mold"}


@dataclass(frozen=True)
class EditState:
    document: ProjectDocument
    project_path: str | None = None


def _copy(state: EditState) -> EditState:
    # JobSpec is mutable. A shared spec would let a later edit rewrite a stored step.
    spec = replace(state.document.spec)
    return EditState(replace(state.document, spec=spec), state.project_path)


class EditHistory:
    def __init__(self, limit: int = 40):
        self.limit = limit
        self.past: list[EditState] = []
        self.future: list[EditState] = []
        self.baseline: EditState | None = None
        self.pending: EditState | None = None

    def reset(self, state: EditState) -> None:
        self.past.clear()
        self.future.clear()
        self.baseline = _copy(state)
        self.pending = None

    def note(self) -> None:
        """Remember the form as it was when this burst of edits began."""
        if self.baseline is not None and self.pending is None:
            self.pending = _copy(self.baseline)

    def commit(self, current: EditState, before: EditState | None = None) -> bool:
        """Record one step. `before` is that step when it is not the open gesture."""
        pending = self.pending if before is None else _copy(before)
        self.pending = None
        current = _copy(current)
        if pending is None or not changes(pending, current):
            self.baseline = current
            return False
        self._push(pending)
        self.future.clear()
        self.baseline = current
        return True

    def undo(self, current: EditState) -> EditState | None:
        if self.pending is not None:
            before = self.pending
            self.pending = None
            if not changes(before, current):
                return self.undo(current)
            self.future.append(_copy(current))
            self.baseline = before
            return before
        if not self.past:
            return None
        self.future.append(_copy(current))
        state = self.past.pop()
        self.baseline = state
        return state

    def redo(self, current: EditState) -> EditState | None:
        if self.pending is not None:
            # Committing a real gesture would clear the redo stack. Leave that gesture open.
            if changes(self.pending, current):
                return None
            self.pending = None
        if not self.future:
            return None
        self._push(_copy(current))
        state = self.future.pop()
        self.baseline = state
        return state

    def undo_pair(self, current: EditState) -> tuple[EditState, EditState] | None:
        """The form Undo would restore, and the form it would leave."""
        if self.pending is not None and changes(self.pending, current):
            return self.pending, current
        if self.past:
            return self.past[-1], current
        return None

    def redo_pair(self, current: EditState) -> tuple[EditState, EditState] | None:
        # A real gesture stays open, but redo must stay available so a refused redo
        # does not look like the future entry is gone.
        if not self.future:
            return None
        return current, self.future[-1]

    def _push(self, state: EditState) -> None:
        self.past.append(state)
        del self.past[:-self.limit]


def changes(before: EditState | None, after: EditState | None) -> list[tuple[str, str, object, object]]:
    """Fields that differ, as (key, label, value before, value after)."""
    if before is None or after is None:
        return []
    skip_width = before.document.auto_width and after.document.auto_width
    old = _values(before)
    new = _values(after)
    found = []
    for key, label, _unit in LABELS:
        if key == "foam_width" and skip_width:
            continue
        if not _equal(old[key], new[key]):
            found.append((key, label, old[key], new[key]))
    return found


def _values(state: EditState) -> dict[str, object]:
    spec = state.document.spec
    values = {name: getattr(spec, name) for name in JobSpec.__dataclass_fields__}
    # The spin. JobSpec.le_margin is 0 when fit-block is off.
    values["le_margin"] = state.document.le_margin
    values["auto_width"] = state.document.auto_width
    values["project_path"] = state.project_path
    return values


def restored_text(before: EditState, after: EditState) -> str:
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


def undo_title(before: EditState, after: EditState) -> str:
    found = changes(before, after)
    if len(found) == 1:
        return f"Undo {found[0][1]}"
    return "Undo"


def redo_title(current: EditState, restored: EditState) -> str:
    found = changes(current, restored)
    if len(found) == 1:
        return f"Redo {found[0][1]}"
    return "Redo"


def _shown(key: str, value) -> str:
    unit = next((item[2] for item in LABELS if item[0] == key), "")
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
