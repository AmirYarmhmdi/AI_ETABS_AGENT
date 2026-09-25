# ETABS Exploration

Utilities and investigation notes for reading ETABS exports, parsing structural
DXF drawings, and producing derived geometry drawings.

## Repository Layout

```text
.
├── 9.7.4/                       ETABS model/result files
├── STR-01-Rev2.dwg              Source structural drawing
├── STR-01-Rev2.dxf              DXF conversion of the structural drawing
├── src/etabs_exploration/       Python package
│   ├── dxf_reader.py            DXF parser and CSV/JSON exporter
│   └── story_exporter.py        ETABS story beam/column DXF exporter
├── read_dxf.py                  Backward-compatible wrapper
├── export_story2_geometry.py    Backward-compatible wrapper
├── dxf-output/                  Generated DXF parsing output
├── etabs-output/                Generated ETABS geometry output
├── docs/                        Proposals and design notes
└── reports/                     Investigation reports
```

## Common Commands

Read and summarize the structural DXF:

```bash
uv run python read_dxf.py STR-01-Rev2.dxf --out dxf-output
```

Export STORY2 beams, columns, continuous-beam groups, and vertical beam
sections from the ETABS text model:

```bash
uv run python export_story2_geometry.py --story STORY2 --out-dir etabs-output
```

The main STORY2 output is:

```text
etabs-output/story2_beams_columns.dxf
```

## Notes

- The current editable ETABS text source is `9.7.4/MadarD.$ET`.
- Generated outputs are kept in `dxf-output/` and `etabs-output/`.
- Root-level Python scripts are thin wrappers; implementation lives under
  `src/etabs_exploration/`.
