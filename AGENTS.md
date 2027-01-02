# WingWire

Stay in Python. The app people run is `python -m wingcut`. The package name is `wingcut`. The public name is WingWire. The folder on disk is still FoamCutter.

`foammaker/` is the older window (`python -m foammaker`). Leave its geometry alone unless a change in this task cannot work without it.

## Run and test

```bash
python -m wingcut
```

Tests:

```bash
/opt/homebrew/bin/python3.14 -m pytest tests/test_wingcut.py
```

`python` is missing here, and system `python3` has no pytest. `.venv/bin` is often blocked. Homebrew Python 3.14 has PySide6, matplotlib, and numpy. Use `.venv/bin/python -m pytest` when that interpreter can run.

This is a desktop Qt app. Check a window change offscreen with `QT_QPA_PLATFORM=offscreen`. Restart the window after a layout change. Do not treat a web preview as the app.

## Layout

- `wingcut/` is the current cutter. Picture and G-code come from the same foam-face numbers.
- `projects/` holds named wings as JSON. Saving writes the wing, not the G-code. `SparrowWingRight`, `SparrowWingLeft`, `SparrowTailRight`, `SparrowTailLeft`, and `SparrowFin` are the sample trainer. Keep them as whole cores that plan without warnings.
- `Airfoils/` holds the `.dat` files. A bare name such as `k3.dat` is found there. Do not put airfoil files or manuals back in the repo root.
- `docs/` holds the screenshots and `controller_manual_and_gcode.pdf`.
- Do not commit `__pycache__`, `settings.json`, `wingcut_settings.json`, `.grok-desktop/`, or absolute paths from this machine. `settings.json` belongs to the old window.

## Cutting

- X and Y are the near tower. A and Z are the far tower. Machine X is 0 at the trailing edge and increases toward the leading edge.
- Right puts the root chord on the X/Y face. Left puts the root chord on the A/Z face. The block stays put. Solve the carriages from those faces. Do not swap the solved carriages afterwards. Flying Wing is a left wing.
- Washout is nose-down about the tip trailing edge, in degrees. Tip shift then moves the whole tip section along the chord. Zero keeps the trailing edges in line. Positive moves the tip toward the leading edge. A shorter tip chord is taper. Extra thickness of 0% keeps the airfoil's own thickness.
- Feed is millimetres per minute. The program writes that number as F with no conversion.
- Kerf shifts the wire centerline half a kerf into the waste. Core offset is outward of the contour. Top mold offset is the other way, applied before the upside-down flip. Bottom mold offset matches the core direction.
- Top mold is cut upside down so the foam you keep is on the bench. Say that the block is turned back over after the cut. Bottom and core are not flipped.
- Mold halves are separate blanks. Their finished faces meet on the back land and stay `front_gap` apart at the front.
- Tower compensation happens only when solving carriages. It is identity when the root offset is 0 and the span equals the tower separation.
- Foam-face plots: the top plot is the X/Y side, the bottom plot is the A/Z side. CNC path shows feed only unless travel moves are on.
- The 3D view is orthographic. One millimetre is the same length on chord, span, and height, including while zooming. Wheel and +/− scale all three axes together. Home resets the zoom. Do not stretch the height.

## Undo

One scroll burst on one field is one step: 700 ms of idle, or focus moving to another field. Tag the gesture with the widget that emitted the edit, not the widget that has focus afterwards. Opening a project is one step, after any open gesture is committed.

Undo stores a project document plus the open path. Restore goes through the same apply path as opening a file. The width and front-foam spins are the values on screen, including a fitted width. Block width does not count as a change while Fit block stays on. Plot view, travel moves, and zoom are not undo steps. NACA and airfoil-path text keep the line edit's own undo while that field is focused.

Redo must not commit an open gesture. A real open change leaves the redo stack alone. A no-op gesture is dropped and redo continues. On macOS, redo is Shift-Command-Z as well as Command-Y.

## Later

`TODO.md` is the list. The next mold change is a tapered V on the top and bottom halves so they align both ways, across the chord and along the span. Do not build that until it is asked for.

## Projects

Write the current job schema. An older key set still opens quietly, and nothing in the window calls the file old. Do not store `project_path` inside the job JSON.
