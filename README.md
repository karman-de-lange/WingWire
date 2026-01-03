# FoamCutter - Hot Wire Foam Cutter G-code Generator

## Overview
FoamCutter generates G-code for hot wire foam cutting machines to create tapered wings with airfoil profiles. Supports Clark-Y (default), NACA 4-digit airfoils, and custom .dat files.

## Features
- **Airfoil Types**: Clark-Y (default), NACA 4-digit (e.g. 2412), custom .dat files
- **Tapered Wings**: Different root/tip chords and thicknesses
- **3D Visualization**: Preview wing surface before cutting
- **Configurable**: Feedrate, clearance, wire length, resolution

## GUI Parameters
```
Airfoil Type: [Clark-Y (default) | NACA | File-based]

Common Parameters:
├── Feedrate (mm/min): 200
├── Clearance (mm): 5
├── Root Chord (mm): 200
├── Root Thickness Offset (%): 0 
├── Tip Chord (mm): 150
├── Tip Thickness offset (%): 0
├── Length/Span (mm): 600
├── Wire Length (mm): 1000
└── Num Points: 100  ← Controls NACA resolution

Dynamic Airfoil Inputs:
├── NACA: 2412 (4-digit code)
└── File: [Browse .dat file]
```

## Usage
1. Select **Airfoil Type** from dropdown
2. Enter **NACA code** (e.g. "2412") or **select .dat file**
3. Set **root/tip dimensions** and other parameters
4. Click **Visualize** to preview 3D wing surface
5. Click **Airfoil** to generate G-code
6. Click **Save G-code** to export

## Simple Shapes (Test Cuts)
- Line/Rectangle: Tip is flat (Z=0, no thickness variation) by default for straight extrusions.
- Circle: Tip mirrors root (Z follows Y) for cylinders; use root/tip params for tapered cones.
- When adding new shapes, always check if tip needs scaling (via tip_chord/root_chord for A, tip_thickness/root_thickness for Z) to avoid accidental flat profiles (Z=0).

## Airfoil Profiles
- **Clark-Y**: Classic airfoil, loaded from `clark_y.dat`
- **NACA 4-digit**: `ABCD` where:
  | Digit | Meaning |
  |-------|---------|
  | A     | Max camber ×100 |
  | B     | Camber position ×10 |
  | CD    | Max thickness ×100 |
- **Custom .dat**: Selig format (name, header, x y coordinates)

## Hot Wire Setup
```
G-code axes:
├── X: Root X Axis
├── Y: Root Y Axis
├── Z: Tip Y axis
└── A: Tip X Axis
```

## Example G-code Output
```
G21 ; mm mode
G17 ; XY plane
G90 ; absolute
M3  ; spindle on


...
M5  ; spindle off
```

## Testing
```bash
pip install -r requirements.txt
pytest tests/
```

All tests pass including:
- ✅ Thickness scaling fix (20mm → 20mm actual)
- ✅ NACA generation with variable point counts
- ✅ Invalid NACA error handling

## Requirements
```
PySide6
matplotlib
numpy
pytest
```

## Run (Windows PowerShell):
```powershell
python -m venv .venv; .\.venv\Scripts\Activate.ps1
pip install -r requirements.txt
python -m foammaker.main
