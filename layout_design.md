# Improved GUI Layout Design for FoamCutter

## Current Layout Analysis

The existing GUI layout in `foammaker/main.py` features:

- **Top Section**: Status labels (`dat_label`, `status_label`)
- **Middle Section**: Horizontal layout containing:
  - QTabWidget with 4 tabs: "Cutting Parameters", "Wing Dimensions", "Foam Block", "Status"
  - "Airfoil Selection" QGroupBox positioned alongside the tabs
- **Bottom Section**: QSplitter with left panel (G-code/Simulation tabs) and right panel (airfoil plots)

The airfoil selection controls (airfoil type dropdown, NACA/file inputs) are currently placed in a separate group box next to the main parameter tabs, creating a disjointed user experience.

## Proposed New Layout Structure

### Overall Layout Hierarchy

```
MainWindow
├── Top: Status Labels
├── Middle: QTabWidget (expanded to 5 tabs)
│   ├── Tab 1: "Airfoil Selection"
│   ├── Tab 2: "Cutting Parameters"
│   ├── Tab 3: "Wing Dimensions"
│   ├── Tab 4: "Foam Block"
│   └── Tab 5: "Status"
└── Bottom: QSplitter (unchanged)
    ├── Left: G-code/Simulation tabs
    └── Right: Airfoil visualization plots
```

### Tab Content Details

#### Tab 1: "Airfoil Selection"
- **Airfoil Type**: ComboBox (NACA/File-based)
- **Dynamic Input Section**:
  - For NACA: "NACA Code" label and input field
  - For File-based: "File Path" label, input field, and browse button
- **Layout**: QVBoxLayout with form-style arrangement matching other tabs

#### Tab 2: "Cutting Parameters" (renamed from current first tab)
- Feedrate (mm/min)
- Clearance (mm)
- Wire Length (mm)

#### Tab 3: "Wing Dimensions" (renamed from current second tab)
- Root Chord (mm)
- Tip Chord (mm)
- Root Thickness Change (%)
- Tip Thickness Change (%)
- Span Length (mm)
- Number of Points

#### Tab 4: "Foam Block" (renamed from current third tab)
- Foam Block Width (mm)
- Foam Block Height (mm)
- Foam Block Depth (mm)

#### Tab 5: "Status" (renamed from current fourth tab)
- Selected airfoil display
- Status messages
- Calculation summary view

## Usability Enhancements

### Logical Progression
The new tab order creates a natural workflow progression:
1. **Select Airfoil** → Choose the fundamental airfoil profile
2. **Configure Cutting** → Set machining parameters
3. **Define Wing Geometry** → Specify dimensional requirements
4. **Set Foam Block** → Define workpiece constraints
5. **Monitor Status** → Review results and feedback

This follows the typical design process: foundation (airfoil) → process parameters → geometry → constraints → validation.

### Visual Coherence
- **Unified Interface**: All configuration parameters now reside within a single tabbed widget, eliminating the awkward side-by-side layout
- **Consistent Styling**: All tabs use the same QGroupBox and QFormLayout patterns
- **Reduced Visual Clutter**: Removes the separate group box that disrupted the tabbed interface flow
- **Better Space Utilization**: More efficient use of horizontal space in the middle section

### Alignment with Related Controls
- **Airfoil Selection First**: Positions the fundamental choice (airfoil type) at the beginning of the configuration sequence
- **Parameter Grouping**: Maintains logical grouping of related parameters within each tab
- **Dependency Awareness**: Places airfoil selection before dependent parameters (wing dimensions that reference the selected airfoil)

### Friction Reduction
- **Streamlined Navigation**: Single tabbed interface eliminates confusion about where to find controls
- **Progressive Disclosure**: Tabs can be accessed in order, reducing cognitive load
- **Consistent Interaction Patterns**: All configuration uses the same tab/form layout paradigm
- **Immediate Feedback**: Status tab remains easily accessible for monitoring changes
- **Reduced Mouse Travel**: All controls consolidated in one area rather than split across horizontal space

## Implementation Considerations

### Code Changes Required
- Move airfoil selection controls from `actions_group` QGroupBox into a new first tab
- Remove the horizontal layout (`tabs_and_buttons`) that placed tabs alongside the group box
- Rename existing tabs to match the new naming convention
- Adjust tab indices and any references to tab ordering
- Maintain all existing functionality and signal connections

### Preserved Functionality
- All existing parameter inputs and their auto-generation connections remain intact
- Dynamic showing/hiding of NACA vs file inputs based on airfoil type selection
- Browse button functionality for file selection
- Status updates and calculation displays

### User Experience Impact
- **Learning Curve**: Minimal - users familiar with tabbed interfaces will adapt quickly
- **Efficiency**: Faster parameter configuration due to logical tab progression
- **Error Reduction**: Clearer organization reduces likelihood of missing important settings
- **Accessibility**: Tabbed navigation is keyboard-accessible and screen reader friendly

This design creates a more intuitive, cohesive, and efficient user interface that guides users through the foam cutting configuration process in a logical, step-by-step manner.