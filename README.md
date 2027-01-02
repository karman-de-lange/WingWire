# WingWire

WingWire writes G-code for a 4-axis hot-wire foam cutter. You describe the wing once. The same numbers draw the foam you keep and the program the machine runs. Cut a whole core, or cut a top mold and a bottom mold from two blanks.

Open the included Flying Wing to see it. That project is a left wing: the root chord sits on the far tower.

![WingWire open on Flying Wing. The foam faces show the tip on X/Y and the root on A/Z. Green is the foam you keep, orange is the hot wire.](docs/images/faces.png)

## Run

Python 3.11 or newer.

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python -m wingcut
```

On Windows, activate with `.venv\Scripts\Activate.ps1`.

The window on the dock is WingWire. An older window is still available with `python -m foammaker`.

## Set the wing

The column on the left is the whole job. The picture on the right follows it. A scroll on a number changes it immediately. Undo is under the project buttons, and also ⌘Z or Ctrl+Z. The status bar names the value that came back.

**Project.** Pick a saved wing, or use Open, Save, and Save As. Projects are the JSON files in `projects/`. Saving writes the wing. It does not write the G-code.

**Airfoil.** NACA 4-digit, such as 2412, or a Selig or Lednicer `.dat` file. Points is how finely the curve is sampled. Extra thickness of 0% keeps the airfoil's own thickness. 10% makes that face 10% thicker.

**Wing.**

| Field | Meaning |
| --- | --- |
| Side | Right puts the root chord on the X/Y tower. Left puts the root chord on the A/Z tower. The block stays where it is. |
| Root chord, tip chord | Tip shorter than root is taper. |
| Span | Length of the wing between the two foam faces. |
| Washout | Tip nose-down, in degrees, rotated about the tip trailing edge. |
| Tip shift | Millimetres the whole tip section then moves along the chord. Zero keeps the trailing edges in line. Positive moves the tip toward the leading edge, which is how a spar stays straight on a swept panel. |

**Cut.**

| Field | Meaning |
| --- | --- |
| Job | Whole core, top mold, or bottom mold. |
| Kerf | Width of foam the hot wire melts. The wire path shifts by half of this, into the waste. Measure it with a test cut. It depends on the wire, the speed, and the foam. |
| Front gap | Clearance between the mold halves ahead of the nose, so clamping the back does not also pinch the front. |
| Back land | Flat foam behind the trailing edge. The mold halves clamp on this land. The core cut enters here. |
| Front foam | Foam ahead of the leading edge, used when the block is fitted to the chord. The mold cut runs out through it. |

**Machine.**

| Field | Meaning |
| --- | --- |
| Block height, block width | The blank. Width is along the chord. |
| Fit block to the chord | Sets the width from the chords, the tip shift, the back land, and the front foam. |
| Tower separation | Distance between the two carriages. |
| Root offset | Distance from the root tower to the root face of the block. |
| Feed | Cutting speed, millimetres per minute. This number is written into the program as F, with no conversion. |
| Wire warmup | Seconds to wait after the wire turns on, before the first move. 0 skips the wait. |

If the block does not fit between the towers, the caption says so and **Save G-code** stays off. A panel longer than the bow has to be two cores. Give both cores the same section where they join, including the tip shift.

## Read the picture

The view menu above the picture has three ways to look at the same cut.

**Foam faces** are the two ends of the blank. The top plot is the X/Y tower. The bottom plot is the A/Z tower. On a left wing those are the tip and the root. On a right wing they are the root and the tip. Trailing edge is at the left of each plot, leading edge to the right. Green is the foam you keep. Orange is the wire on that face. The pale lines on either side of the wire are the kerf.

**CNC path** is the feed the machine runs, and nothing else. The top plot is the root carriage, X horizontal and Y vertical. The bottom plot is the tip carriage, A horizontal and Z vertical. Tick **Show travel moves** to add the dashed moves above the block.

![The CNC path for Flying Wing. Solid lines are the feed on the root carriage and the tip carriage.](docs/images/path.png)

**3D** puts the wing in the block, with the hot wire in orange. Scroll, or use + and −, to zoom. One millimetre stays the same length on chord, span, and height, including while you zoom. Home on the toolbar resets the zoom. Drag to turn the block.

![Flying Wing in three dimensions. The green sheet is the wing inside the foam block.](docs/images/wing3d.png)

## Cores and molds

**Whole core** is one closed cut. The core drops out of the block. The wire runs outside the core by half the kerf and enters through the back land.

**Top mold** and **bottom mold** are two blanks and two programs. They clamp on the back land and stay apart at the front by the front gap. The wire sits half a kerf into the waste, so the finished faces meet.

Cut the top mold upside down. Foam springs up while the wire is moving, so the foam you want to keep has to be the part on the bench. After the cut, turn that block over to close the mold. The bottom mold is already that way up. In the picture the dashed line is the other block.

![Top mold of Flying Wing. The blank is upside down, the kept foam is on the bench, and the dashed line is the bottom block.](docs/images/top-mold.png)

![Bottom mold of Flying Wing. The kept foam is on the bench, and the dashed line is the top block.](docs/images/bottom-mold.png)

## Save the G-code

**Save G-code…** writes the program for the job on screen. A mold needs two files, one for each blank.

The file is millimetres, absolute. The wire turns on, waits for the warmup, rapids up to 15 mm above the block, moves across, feeds down, follows the wing on all four axes, feeds back up, and turns off.

```gcode
(WingWire Whole core GRUMMAN K-3 AIRFOIL)
(root 262.0 tip 165.0 span 600.0 washout 2.00)
(kerf 2.00 mm, front gap 2.00 mm, back land 15.0 mm)
(Left wing. Root chord on A Z, tip chord on X Y.)
(feed 40.0 mm/min)
G21
G90
M3
G4 P5
G0 Y65.000 Z65.000
G0 X... A...
G1 X... Y... Z... A... F40.0
M5
```

F is the Feed field in millimetres per minute. The same number is in the header. A controller that treats F as millimetres per second will run sixty times too fast, so set the controller to millimetres per minute before cutting.

A tip shift other than zero is named in that header. The picture and the program both use it, so saving the G-code again does not put the trailing edges back in line.

X and Y are the near carriage. A and Z are the far carriage. A is horizontal, the same direction as X. Z is vertical, the same direction as Y. Machine X = 0 is the trailing-edge side of the table, and X increases toward the leading edge.

The carriages are not a copy of the foam face unless the block spans the whole tower gap. WingWire solves the two carriages so a straight wire hits both faces.

## Sparrow

Sparrow is a small trainer cut as five cores. The projects start with `Sparrow`. Flying Wing is still the single-panel example.

Glue the two wing panels at the root for a 1000 mm wing, and the two tail panels the same way for a 440 mm tail. The fin is cut flat. Its root chord is the base. Stand that core up after the cut.

| Cut | Blank (width × height × span) | Towers |
| --- | --- | --- |
| SparrowWingRight, SparrowWingLeft | 220 × 40 × 500 mm | 700 mm apart, root face 100 mm in |
| SparrowTailRight, SparrowTailLeft | 150 × 30 × 220 mm | 420 mm apart, root face 100 mm in |
| SparrowFin | 180 × 30 × 180 mm | 380 mm apart, root face 100 mm in |

The wing is a Clark Y section with 2° of washout. The tail and the fin are NACA 0009, with no washout. Kerf is 2 mm and the feed is 40 mm/min, written as F40.

Slide the towers to the gap written in that file before cutting. A short block on a wide bow makes the far carriage move very little. Right puts the root on the X/Y tower. Left puts the root on the A/Z tower.

## Tests

```bash
pytest tests/
```
