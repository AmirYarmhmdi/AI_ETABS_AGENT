# ETABS and DWG File Investigation Report

Workspace:

```text
/Users/amiryarmohamadi/etabs-exploration
```

Date of investigation: 2026-09-24

## Executive Summary

This repository contains:

- One AutoCAD structural drawing: `STR-01-Rev2.dwg`
- One ETABS 9.x model/result folder: `9.7.4/`

The important finding is that the ETABS model is partly accessible through a text export:

```text
9.7.4/MadarD.$ET
```

That file is readable and contains the model definition: materials, sections, stories, grids, geometry, assignments, loads, response spectrum cases, load combinations, design preferences, and analysis options.

The main ETABS databases, including `MadarD.EDB`, `MadarD_Period.EDB`, and `MadarD.ebk`, are proprietary binary files. They are technically readable as bytes, but not meaningfully readable as engineering data without ETABS or reverse engineering.

The DWG file is also binary/proprietary. It should be read through AutoCAD, ODA File Converter, BricsCAD, DraftSight, or converted to DXF for programmatic parsing.

## What "Readable" Means

There are three practical readability levels:

| Level | Meaning | Safe for AI/tooling? |
| --- | --- | --- |
| Directly readable | Plain text with recognizable ETABS records or output tables | Yes |
| Partially readable | Binary file contains some extractable strings, labels, or fragments | Only for inspection, not reliable editing |
| Not meaningfully readable | Binary/proprietary numeric storage or solver scratch data | No, use ETABS/exported tables instead |

So, when asking whether the internal ETABS files are readable:

Yes, they can be opened as bytes, and some contain recognizable text fragments.

No, most of them are not meaningfully readable as a stable model/result format. They should not be edited directly.

## Main Files

| File | Type | Readability | Notes |
| --- | --- | --- | --- |
| `STR-01-Rev2.dwg` | AutoCAD DWG 2013-2017 | Binary/proprietary | Use AutoCAD/ODA conversion to DXF for parsing. |
| `9.7.4/MadarD.EDB` | ETABS model database | Binary/proprietary | Main ETABS model. Do not edit directly. |
| `9.7.4/MadarD_Period.EDB` | ETABS model/database | Binary/proprietary | Likely alternate/period-check model. |
| `9.7.4/MadarD.ebk` | ETABS backup database | Binary/proprietary | Backup copy of model database. |
| `9.7.4/MadarD.$ET` | ETABS text model export | Directly readable | Best file for AI parsing/modification. |
| `9.7.4/MadarD.OUT` | ETABS analysis output | Directly readable | Contains analysis results, modal periods, mass participation, etc. |
| `9.7.4/MadarD.LOG` | ETABS analysis log | Directly readable | Contains solver status and warnings/failures. |
| `9.7.4/MadarD.$og` | ETABS progress/output log | Directly readable | Similar to runtime analysis progress log. |

## ETABS Text Model: `MadarD.$ET`

This is the most important automation file.

It is a 9,374-line text export. It contains structured sections:

```text
$ PROGRAM INFORMATION
$ CONTROLS
$ STORIES - IN SEQUENCE FROM TOP
$ DIAPHRAGM NAMES
$ GRIDS
$ MATERIAL PROPERTIES
$ FRAME SECTIONS
$ REBAR DEFINITIONS
$ CONCRETE SECTIONS
$ WALL/SLAB/DECK PROPERTIES
$ POINT COORDINATES
$ LINE CONNECTIVITIES
$ AREA CONNECTIVITIES
$ POINT ASSIGNS
$ LINE ASSIGNS
$ AREA ASSIGNS
$ STATIC LOADS
$ LINE OBJECT LOADS
$ AREA OBJECT LOADS
$ ANALYSIS OPTIONS
$ FUNCTIONS
$ RESPONSE SPECTRUM CASES
$ LOAD COMBINATIONS
$ CONCRETE DESIGN PREFERENCES
$ CONCRETE DESIGN OVERWRITES
$ LOG
$ END OF MODEL FILE
```

This file is suitable for an AI-agent toolchain.

An agent can parse it, inspect the model, make controlled edits, and write a modified copy. After that, ETABS should import/open the modified model and run the analysis/design.

## Model Summary From `MadarD.$ET`

Units:

```text
TON, M
```

Program in text export:

```text
ETABS 9.7.4
```

Output/log version observed:

```text
ETABS 9.6.0.0
```

This version mismatch should be treated carefully. A future automation pipeline should standardize the ETABS version used to import, run, and export.

Model scale/counts:

| Item | Count |
| --- | ---: |
| Stories including base | 9 |
| Point definitions | 326 |
| Line definitions | 66 |
| Area definitions | 323 |
| Point assignments | 360 |
| Line assignments | 822 |
| Area assignments | 729 |
| Load cases | 42 |
| Line loads | 207 |
| Area loads | 976 |
| Load combination records | 3288 |
| Response spectrum case records | 18 |
| Concrete design overwrite records | 374 |
| Eigen modes requested | 21 |

Analysis formation from logs:

| Item | Count |
| --- | ---: |
| Joint elements formed | 653 |
| Frame elements formed | 830 |
| Shell elements formed | 455 |
| Constraints formed | 9 |
| Equilibrium equations | 2217 |

## Materials

Material records are directly readable and editable in `MadarD.$ET`.

Materials found include:

- `STEEL`
- `CONC`
- `OTHER`
- `ST37`
- `C25`
- `C25M0`

Example concrete material:

```text
MATERIAL  "C25"  M 0.2548271  W 2.500344  TYPE "ISOTROPIC"  E 2400000  U 0.2  A 9.89999989542412E-06
MATERIAL  "C25"  DESIGNTYPE "CONCRETE"  FY 40788.65  FC 2549.291  FYS 40788.65
```

An AI agent can modify:

- Elastic modulus `E`
- Weight density `W`
- Mass density `M`
- Poisson ratio `U`
- Thermal coefficient `A`
- Concrete strength `FC`
- Rebar/yield strength fields such as `FY` and `FYS`

All such changes must respect ETABS units.

## Frame Sections

Frame section records are directly readable and editable.

Examples:

```text
FRAMESECTION  "B3030"  MATERIAL "C25"  SHAPE "Rectangular"  D 0.3  B 0.3
FRAMESECTION  "B4060"  MATERIAL "C25"  SHAPE "Rectangular"  D 0.6  B 0.4
FRAMESECTION  "C4070-20T25"  MATERIAL "C25"  SHAPE "Rectangular"  D 0.7  B 0.4
FRAMESECTION  "CC50-14T25"  MATERIAL "C25"  SHAPE "Circle"  D 0.5
```

For rectangular concrete members:

- `D` is section depth
- `B` is section width

For circular sections:

- `D` is diameter

Section modifiers are also present:

```text
FRAMESECTION  "B4060"  MMOD 0.917  WMOD 0.917
FRAMESECTION  "B4040"  MMOD 0.875  WMOD 0.875
FRAMESECTION  "B2530"  MMOD 0.833  WMOD 0.833
```

These are important because changing only the gross geometry may not fully describe the analytical stiffness/weight behavior if modifiers remain.

## Concrete Section Design Data

Concrete design metadata is separate from frame geometry.

Example:

```text
CONCRETESECTION  "C4070-20T25"  TYPE "COLUMN"  PATTERN "R-8-4"  TRANSREINF "TIES"  COVER 0.0625  REBAR "25d"  DESIGNCHECK "CHECK"
```

An agent that changes concrete sections should consider both:

- `FRAMESECTION`, for physical/analytical geometry
- `CONCRETESECTION`, for rebar pattern, cover, bar size, and design behavior

## Assignments

Line objects are assigned frame sections by story.

Example:

```text
LINEASSIGN  "C16"  "STORY1"  SECTION "C4060-18T25"  ANG  90
LINEASSIGN  "C17"  "STORY1"  SECTION "C4060-18T25"  ANG  0
LINEASSIGN  "B6"  "STORY7"  SECTION "B4040"  ANG  0
```

This enables useful agent operations:

- List all columns per story
- Find where a section is used
- Change all members using one section to another
- Change only selected beams/columns on selected stories
- Check whether assignments refer to valid section names

## Analysis Options

Analysis settings are readable:

```text
ACTIVEDOF "UX UY UZ RX RY RZ"
DYNAMICS  MODES 21  MODETYPE "EIGEN"  TOL 0.0000001
PDELTA  METHOD "ITERATIVE"  MAXITER 1  TOLD 0.001
```

Mass source is also readable:

```text
MASSOPTIONS  GRAVITY 9.80665  SOURCE "LOADS"
MASSOPTIONS  LOAD "SELF"  FACTOR 1
MASSOPTIONS  LOAD "SDEAD"  FACTOR 1
MASSOPTIONS  LOAD "PART"  FACTOR 1
MASSOPTIONS  LOAD "LL1"  FACTOR 0.2
```

The current P-Delta settings use only one iteration:

```text
PDELTA  METHOD "ITERATIVE"  MAXITER 1  TOLD 0.001
```

That is relevant because the analysis log says P-Delta did not converge.

## Current Analysis Status

`MadarD.LOG` reports:

```text
ITERATION DID NOT CONVERGE
P - DELTA ITERATION FAILED
```

This is a major status flag. The model still proceeded to eigen and response spectrum analysis, but an AI-agent workflow should treat this as a failed or warning state.

Modal result highlights from `MadarD.OUT`:

| Mode | Period |
| ---: | ---: |
| 1 | 1.311320 s |
| 2 | 1.275838 s |
| 3 | 1.155345 s |

Cumulative participating mass at mode 21:

| Direction | Cumulative mass |
| --- | ---: |
| UX | 94.4042% |
| UY | 95.1701% |
| UZ | 15.8121% |

## Are the Other ETABS Files Readable?

Mostly no, not in a useful engineering sense.

They are binary ETABS internal files. Some can be opened by byte tools, and some contain text fragments or recognizable labels, but they are not stable, documented, human-readable model files.

They should be treated as generated solver/model/result artifacts.

### Directly Readable Files

| File | Description |
| --- | --- |
| `MadarD.$ET` | Full ETABS text model export. Best automation target. |
| `MadarD.OUT` | Text analysis output. Useful for results parsing. |
| `MadarD.LOG` | Text analysis log. Useful for solver status. |
| `MadarD.$og` | Text runtime/progress log. |
| `MadarD.lbl` | ASCII text, but long-line label-like data. Limited semantic value. |
| `MadarD.lbm` | ASCII text, but long-line label-like data. Limited semantic value. |
| `MadarD.LBN` | Very small ASCII text-like file. Limited value. |

### Binary Or Proprietary Files

These are not meaningfully readable without ETABS or reverse engineering:

```text
MadarD.CQC
MadarD.CSE
MadarD.CSG
MadarD.EDB
MadarD.EV
MadarD.F1
MadarD.F3
MadarD.F4
MadarD.ID
MadarD.K
MadarD.K1
MadarD.K3
MadarD.K4
MadarD.L3
MadarD.M1
MadarD.M3
MadarD.M4
MadarD.MAS
MadarD.PAR
MadarD.PPD
MadarD.T3
MadarD.T4
MadarD.U
MadarD.U1
MadarD.V
MadarD.V1
MadarD.W
MadarD.W1
MadarD.XMJ
MadarD.Y1
MadarD.Y3
MadarD.Y4
MadarD.Z1
MadarD.Z3
MadarD.Z4
MadarD.csj
MadarD.csp
MadarD.ebk
MadarD.fun
MadarD.jcj
MadarD.job
MadarD.lin
MadarD.mod
MadarD.msh
MadarD.mtl
MadarD.p1m
MadarD.p3
MadarD.p4
MadarD.pde
MadarD.rsi
MadarD.rsp
MadarD.sec
MadarD.sev
MadarD.shs
MadarD.xyz
MadarD_Period.EDB
```

Some of these names strongly suggest solver/result content:

- `K`, `K1`, `K3`, `K4`: likely stiffness-related matrices/results
- `M`, `M1`, `M3`, `M4`, `MAS`: likely mass or modal/result data
- `U`, `V`, `W`, `Y`, `Z`: likely displacement/result component files
- `msh`: mesh data
- `CQC`: modal/response spectrum combination data
- `sec`, `mtl`: section/material internal binary storage

Those interpretations are inferred from ETABS naming patterns and file sizes. They should not be considered a documented file schema.

## Can These Binary Files Be Reverse Engineered?

In theory, yes. In practice, it is not the recommended path.

Reasons:

- ETABS binary formats are proprietary and version-specific.
- Numeric records may depend on internal indexes, not object names.
- Editing one binary result/work file without updating related files can corrupt the model or produce inconsistent results.
- Many files are analysis outputs, not source model definitions.
- The same engineering information is already available in safer forms through `$ET`, `.OUT`, `.LOG`, and ETABS table exports.

For AI-agent work, reverse engineering these files would be fragile and unnecessary unless the goal is forensic recovery from damaged ETABS files.

## DWG Readability

`STR-01-Rev2.dwg` is AutoCAD DWG 2013-2017 binary format.

It is not a text drawing format. Raw inspection only gives scattered metadata and fragments.

Recommended approach:

1. Convert DWG to DXF.
2. Parse DXF with a library such as `ezdxf`.
3. Extract:
   - layers
   - grids
   - dimensions
   - text labels
   - column marks
   - beam marks
   - section callouts
4. Compare extracted drawing data against ETABS assignments.

Do not directly edit the DWG binary with a custom agent.

## Recommended AI-Agent Architecture

### 1. ETABS Text Parser

Parse `MadarD.$ET` into structured objects:

- stories
- grids
- materials
- frame sections
- concrete sections
- points
- lines
- areas
- line assignments
- area assignments
- load cases
- object loads
- response spectrum cases
- load combinations
- design preferences

### 2. Query Tools

Useful tool commands:

```text
list_materials()
list_frame_sections()
list_concrete_sections()
list_story_members(story)
find_section_usage(section_name)
summarize_load_cases()
summarize_response_spectrum_cases()
summarize_analysis_options()
```

### 3. Modification Tools

Useful safe commands:

```text
change_material_property(material, property, value)
change_rectangular_section(section, B, D)
change_circular_section(section, D)
change_section_material(section, material)
assign_frame_section(object_id, story, section)
bulk_assign_frame_section(filter, section)
change_pdelta_settings(max_iter, tolerance)
change_response_spectrum_scale(case, direction, scale_factor)
```

Each modification should write a new copy, not overwrite the original.

### 4. Validation Tools

Before importing back into ETABS:

```text
validate_all_assigned_sections_exist()
validate_all_materials_exist()
validate_story_names()
validate_numeric_units()
validate_duplicate_section_names()
validate_section_design_data_consistency()
```

### 5. Runner Tool

Actual analysis requires ETABS.

This Mac workspace does not show ETABS, AutoCAD, or Wine installed. A runner should be built on a Windows machine with ETABS installed.

Possible runner workflow:

```text
modified $ET or E2K/text model
-> ETABS import/open
-> save new EDB
-> run analysis
-> run concrete design
-> export tables/logs/results
-> parse output
-> report pass/fail
```

If ETABS OAPI/COM is available, prefer API automation over manually editing/importing text files.

## Practical Answer To Your Goal

Can you understand these files?

Yes. The repository contains enough readable ETABS data to understand the model structure.

Are the files readable?

- `MadarD.$ET`, `MadarD.OUT`, `MadarD.LOG`, and `MadarD.$og`: yes, directly readable.
- DWG and EDB files: no, not directly as meaningful text.
- Internal result/work files: only partly at byte/string level, not reliable for engineering interpretation or editing.

Can you create tools to modify them?

Yes. Build tools around `MadarD.$ET` and/or ETABS API.

Can you change section, material, and geometry?

Yes:

- Materials are in `$ MATERIAL PROPERTIES`.
- Section geometry is in `$ FRAME SECTIONS`.
- Concrete design/rebar metadata is in `$ CONCRETE SECTIONS`.
- Frame assignments are in `$ LINE ASSIGNS`.
- Geometry is in `$ POINT COORDINATES`, `$ LINE CONNECTIVITIES`, and `$ AREA CONNECTIVITIES`.

Geometry modification is possible but higher risk than changing materials/sections/assignments.

Can you run it again?

Not from the current Mac workspace unless ETABS is installed or accessible somewhere. The correct target environment is Windows with ETABS 9.7.4 or a compatible ETABS version.

## Key Warning

The current analysis log reports:

```text
P - DELTA   I T E R A T I O N   F A I L E D
```

Any AI-agent pipeline should check this automatically after every run. A model should not be treated as successfully analyzed simply because output files exist.

## Final Recommendation

Use `MadarD.$ET` as the source-of-truth text interface for inspection and controlled edits, then use ETABS itself to validate, save, analyze, design, and export results.

Do not edit `MadarD.EDB` or the other binary internal files directly.

For the drawing, convert `STR-01-Rev2.dwg` to DXF before attempting automated extraction or comparison.
