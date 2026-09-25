from __future__ import annotations

import argparse
import csv
import json
import math
import shlex
from collections import defaultdict
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import ezdxf


TOL = 1e-3
ANGLE_TOL = 1e-4
SECTION_SPACING = 1.0


@dataclass(frozen=True)
class Point:
    name: str
    x: float
    y: float
    z: float = 0.0


@dataclass(frozen=True)
class LineObject:
    name: str
    kind: str
    i: str
    j: str


@dataclass(frozen=True)
class Section:
    name: str
    material: str | None
    shape: str | None
    d: float | None
    b: float | None
    design_type: str | None = None


@dataclass(frozen=True)
class Member:
    name: str
    story: str
    kind: str
    section: str
    section_data: Section
    start: Point
    end: Point
    angle: float
    continuous_group: str | None = None

    @property
    def length(self) -> float:
        return math.hypot(self.end.x - self.start.x, self.end.y - self.start.y)


def _tokens(line: str) -> list[str]:
    return shlex.split(line, posix=True)


def _keyword_value(tokens: list[str], keyword: str) -> str | None:
    try:
        return tokens[tokens.index(keyword) + 1]
    except (ValueError, IndexError):
        return None


def _keyword_float(tokens: list[str], keyword: str) -> float | None:
    value = _keyword_value(tokens, keyword)
    return float(value) if value is not None else None


def parse_etabs_text(path: Path) -> dict[str, Any]:
    points: dict[str, Point] = {}
    lines: dict[str, LineObject] = {}
    sections: dict[str, Section] = {}
    concrete_types: dict[str, str] = {}
    grids: list[dict[str, Any]] = []
    line_assigns: dict[tuple[str, str], dict[str, Any]] = {}
    stories: list[dict[str, Any]] = []

    for raw_line in path.read_text(encoding="ascii", errors="ignore").splitlines():
        line = raw_line.strip()
        if not line or line.startswith("$"):
            continue
        tokens = _tokens(line)
        if not tokens:
            continue

        record_type = tokens[0]
        if record_type == "STORY":
            name = tokens[1]
            stories.append(
                {
                    "name": name,
                    "height": _keyword_float(tokens, "HEIGHT"),
                    "elev": _keyword_float(tokens, "ELEV"),
                }
            )
        elif record_type == "GENGRID":
            grids.append(
                {
                    "label": _keyword_value(tokens, "LABEL"),
                    "xa": _keyword_float(tokens, "XA"),
                    "ya": _keyword_float(tokens, "YA"),
                    "xb": _keyword_float(tokens, "XB"),
                    "yb": _keyword_float(tokens, "YB"),
                }
            )
        elif record_type == "FRAMESECTION":
            name = tokens[1]
            existing = sections.get(name)
            sections[name] = Section(
                name=name,
                material=_keyword_value(tokens, "MATERIAL")
                or (existing.material if existing else None),
                shape=_keyword_value(tokens, "SHAPE") or (existing.shape if existing else None),
                d=_keyword_float(tokens, "D") if "D" in tokens else (existing.d if existing else None),
                b=_keyword_float(tokens, "B") if "B" in tokens else (existing.b if existing else None),
                design_type=concrete_types.get(name) or (existing.design_type if existing else None),
            )
        elif record_type == "CONCRETESECTION":
            name = tokens[1]
            concrete_types[name] = _keyword_value(tokens, "TYPE") or ""
            if name in sections:
                current = sections[name]
                sections[name] = Section(
                    name=current.name,
                    material=current.material,
                    shape=current.shape,
                    d=current.d,
                    b=current.b,
                    design_type=concrete_types[name],
                )
        elif record_type == "POINT":
            z = float(tokens[4]) if len(tokens) > 4 else 0.0
            points[tokens[1]] = Point(tokens[1], float(tokens[2]), float(tokens[3]), z)
        elif record_type == "LINE":
            lines[tokens[1]] = LineObject(tokens[1], tokens[2], tokens[3], tokens[4])
        elif record_type == "LINEASSIGN" and "SECTION" in tokens:
            name = tokens[1]
            story = tokens[2]
            line_assigns[(name, story)] = {
                "section": _keyword_value(tokens, "SECTION"),
                "angle": _keyword_float(tokens, "ANG") or 0.0,
            }

    for name, design_type in concrete_types.items():
        if name in sections and sections[name].design_type is None:
            current = sections[name]
            sections[name] = Section(
                name=current.name,
                material=current.material,
                shape=current.shape,
                d=current.d,
                b=current.b,
                design_type=design_type,
            )

    return {
        "points": points,
        "lines": lines,
        "sections": sections,
        "grids": grids,
        "line_assigns": line_assigns,
        "stories": stories,
    }


def story_elevations(stories: list[dict[str, Any]]) -> dict[str, float]:
    base_index = next((i for i, story in enumerate(stories) if story["elev"] is not None), None)
    if base_index is None:
        return {}

    elevations = {stories[base_index]["name"]: float(stories[base_index]["elev"])}
    current = elevations[stories[base_index]["name"]]
    for story in reversed(stories[:base_index]):
        current += float(story["height"] or 0.0)
        elevations[story["name"]] = current
    return elevations


def story_heights(stories: list[dict[str, Any]]) -> dict[str, float]:
    return {
        story["name"]: float(story["height"])
        for story in stories
        if story["height"] is not None
    }


def build_story_members(model: dict[str, Any], story: str) -> tuple[list[Member], list[Member]]:
    points: dict[str, Point] = model["points"]
    lines: dict[str, LineObject] = model["lines"]
    sections: dict[str, Section] = model["sections"]
    line_assigns: dict[tuple[str, str], dict[str, Any]] = model["line_assigns"]

    beams: list[Member] = []
    columns: list[Member] = []
    for (line_name, assign_story), assign in line_assigns.items():
        if assign_story != story:
            continue
        line = lines.get(line_name)
        if line is None or assign["section"] in (None, "NONE"):
            continue
        section = sections.get(assign["section"])
        if section is None:
            continue
        start = points[line.i]
        end = points[line.j]
        member = Member(
            name=line.name,
            story=story,
            kind=line.kind,
            section=section.name,
            section_data=section,
            start=start,
            end=end,
            angle=float(assign["angle"]),
        )
        if line.kind == "BEAM":
            beams.append(member)
        elif line.kind == "COLUMN":
            columns.append(member)

    grouped_beams = assign_continuous_groups(beams)
    return grouped_beams, columns


def _round_key(value: float) -> int:
    return round(value / TOL)


def _beam_group_key(member: Member) -> tuple[Any, ...]:
    ux, uy = _unit_vector(member.start, member.end)
    if ux < -TOL or (abs(ux) <= TOL and uy < -TOL):
        ux, uy = -ux, -uy
    angle = math.atan2(uy, ux)
    offset = -uy * member.start.x + ux * member.start.y
    z_avg = (member.start.z + member.end.z) / 2.0
    return (round(angle / ANGLE_TOL), _round_key(offset), _round_key(z_avg))


def assign_continuous_groups(beams: list[Member]) -> list[Member]:
    buckets: dict[tuple[Any, ...], list[Member]] = defaultdict(list)
    for beam in beams:
        buckets[_beam_group_key(beam)].append(beam)

    group_ids: dict[str, str] = {}
    group_index = 1
    for key, bucket in buckets.items():
        intervals: list[tuple[float, float, Member]] = []
        for beam in bucket:
            ux, uy = _unit_vector(beam.start, beam.end)
            if ux < -TOL or (abs(ux) <= TOL and uy < -TOL):
                ux, uy = -ux, -uy
            a = beam.start.x * ux + beam.start.y * uy
            b = beam.end.x * ux + beam.end.y * uy
            intervals.append((min(a, b), max(a, b), beam))
        intervals.sort(key=lambda item: (item[0], item[1], item[2].name))

        current_end: float | None = None
        current_members: list[Member] = []
        for start, end, beam in intervals:
            if current_end is None or start <= current_end + TOL:
                current_members.append(beam)
                current_end = end if current_end is None else max(current_end, end)
            else:
                group_name = f"CG{group_index:02d}"
                for member in current_members:
                    group_ids[member.name] = group_name
                group_index += 1
                current_members = [beam]
                current_end = end

        if current_members:
            group_name = f"CG{group_index:02d}"
            for member in current_members:
                group_ids[member.name] = group_name
            group_index += 1

    return [
        Member(
            name=beam.name,
            story=beam.story,
            kind=beam.kind,
            section=beam.section,
            section_data=beam.section_data,
            start=beam.start,
            end=beam.end,
            angle=beam.angle,
            continuous_group=group_ids.get(beam.name),
        )
        for beam in beams
    ]


def _unit_vector(start: Point, end: Point) -> tuple[float, float]:
    dx = end.x - start.x
    dy = end.y - start.y
    length = math.hypot(dx, dy)
    if length < TOL:
        return (1.0, 0.0)
    return (dx / length, dy / length)


def _column_half_extent_along(column: Member, ux: float, uy: float) -> float:
    section = column.section_data
    if (section.shape or "").lower() == "circle":
        return (section.d or 0.4) / 2.0

    width = section.b or section.d or 0.4
    depth = section.d or section.b or 0.4
    angle = math.radians(column.angle)
    local_x = (math.cos(angle), math.sin(angle))
    local_y = (-math.sin(angle), math.cos(angle))
    return (
        abs(ux * local_x[0] + uy * local_x[1]) * width / 2.0
        + abs(ux * local_y[0] + uy * local_y[1]) * depth / 2.0
    )


def _column_by_point(columns: list[Member]) -> dict[str, Member]:
    return {column.start.name: column for column in columns}


def _trimmed_beam_endpoints(
    beam: Member,
    columns_by_point: dict[str, Member],
) -> tuple[tuple[float, float], tuple[float, float]]:
    ux, uy = _unit_vector(beam.start, beam.end)
    start_trim = 0.0
    end_trim = 0.0

    start_column = columns_by_point.get(beam.start.name)
    if start_column is not None:
        start_trim = _column_half_extent_along(start_column, ux, uy)

    end_column = columns_by_point.get(beam.end.name)
    if end_column is not None:
        end_trim = _column_half_extent_along(end_column, ux, uy)

    length = beam.length
    if start_trim + end_trim >= length - TOL:
        start_trim = end_trim = 0.0

    start = (beam.start.x + ux * start_trim, beam.start.y + uy * start_trim)
    end = (beam.end.x - ux * end_trim, beam.end.y - uy * end_trim)
    return start, end


def draw_parametric_beam(
    msp: Any,
    beam: Member,
    width: float,
    start_xy: tuple[float, float] | None = None,
    end_xy: tuple[float, float] | None = None,
    layer_outline: str = "BEAM_OUTLINE",
    layer_axis: str = "BEAM_AXIS",
) -> None:
    ux, uy = _unit_vector(beam.start, beam.end)
    px, py = -uy, ux
    hw = width / 2.0
    start_xy = start_xy or (beam.start.x, beam.start.y)
    end_xy = end_xy or (beam.end.x, beam.end.y)
    p1 = (start_xy[0] + px * hw, start_xy[1] + py * hw)
    p2 = (end_xy[0] + px * hw, end_xy[1] + py * hw)
    p3 = (end_xy[0] - px * hw, end_xy[1] - py * hw)
    p4 = (start_xy[0] - px * hw, start_xy[1] - py * hw)
    msp.add_lwpolyline([p1, p2, p3, p4, p1], dxfattribs={"layer": layer_outline})
    msp.add_line(start_xy, end_xy, dxfattribs={"layer": layer_axis})


def _rotated_rectangle(cx: float, cy: float, width: float, depth: float, angle_deg: float) -> list[tuple[float, float]]:
    angle = math.radians(angle_deg)
    ux, uy = math.cos(angle), math.sin(angle)
    vx, vy = -math.sin(angle), math.cos(angle)
    hw = width / 2.0
    hd = depth / 2.0
    corners = [
        (-hw, -hd),
        (hw, -hd),
        (hw, hd),
        (-hw, hd),
        (-hw, -hd),
    ]
    return [(cx + a * ux + b * vx, cy + a * uy + b * vy) for a, b in corners]


def draw_column(msp: Any, column: Member) -> None:
    section = column.section_data
    center = column.start
    if (section.shape or "").lower() == "circle":
        msp.add_circle(
            (center.x, center.y),
            radius=(section.d or 0.4) / 2.0,
            dxfattribs={"layer": "COLUMNS"},
        )
    else:
        width = section.b or section.d or 0.4
        depth = section.d or section.b or 0.4
        msp.add_lwpolyline(
            _rotated_rectangle(center.x, center.y, width, depth, column.angle),
            dxfattribs={"layer": "COLUMNS"},
        )
    msp.add_text(
        f"{column.name} {column.section}",
        height=0.12,
        dxfattribs={"layer": "COLUMN_LABELS"},
    ).set_placement((center.x + 0.12, center.y + 0.12))


def _add_layers(doc: ezdxf.EzDxf) -> None:
    layer_specs = {
        "GRIDS": 8,
        "GRID_LABELS": 8,
        "BEAM_OUTLINE": 1,
        "BEAM_AXIS": 5,
        "BEAM_LABELS": 7,
        "CONTINUOUS_BEAMS": 6,
        "COLUMNS": 3,
        "COLUMN_LABELS": 3,
        "BEAM_VERTICAL_SECTIONS": 4,
        "BEAM_VERTICAL_LABELS": 7,
        "BEAM_SECTION_SUPPORTS": 3,
        "INFO": 2,
    }
    for name, color in layer_specs.items():
        if name not in doc.layers:
            doc.layers.add(name=name, color=color)


def _draw_grids(msp: Any, grids: list[dict[str, Any]]) -> None:
    for grid in grids:
        if None in (grid["xa"], grid["ya"], grid["xb"], grid["yb"]):
            continue
        start = (grid["xa"], grid["ya"])
        end = (grid["xb"], grid["yb"])
        msp.add_line(start, end, dxfattribs={"layer": "GRIDS"})
        label_x = end[0]
        label_y = end[1]
        msp.add_text(
            str(grid["label"]),
            height=0.22,
            dxfattribs={"layer": "GRID_LABELS"},
        ).set_placement((label_x + 0.12, label_y + 0.12))


def _draw_continuous_groups(msp: Any, beams: list[Member]) -> None:
    groups: dict[str, list[Member]] = defaultdict(list)
    for beam in beams:
        if beam.continuous_group:
            groups[beam.continuous_group].append(beam)

    for group_name, group_beams in groups.items():
        if not group_beams:
            continue
        ux, uy = _unit_vector(group_beams[0].start, group_beams[0].end)
        if ux < -TOL or (abs(ux) <= TOL and uy < -TOL):
            ux, uy = -ux, -uy
        nx, ny = -uy, ux
        points = [beam.start for beam in group_beams] + [beam.end for beam in group_beams]
        projections = [point.x * ux + point.y * uy for point in points]
        offsets = [point.x * nx + point.y * ny for point in points]
        t1 = min(projections)
        t2 = max(projections)
        offset = sum(offsets) / len(offsets)
        start = (ux * t1 + nx * offset, uy * t1 + ny * offset)
        end = (ux * t2 + nx * offset, uy * t2 + ny * offset)
        label = (
            ux * ((t1 + t2) / 2.0) + nx * (offset + 0.35),
            uy * ((t1 + t2) / 2.0) + ny * (offset + 0.35),
        )
        msp.add_line(start, end, dxfattribs={"layer": "CONTINUOUS_BEAMS"})
        msp.add_text(
            group_name,
            height=0.16,
            dxfattribs={"layer": "CONTINUOUS_BEAMS"},
        ).set_placement(label)


def _group_beams(beams: list[Member]) -> dict[str, list[Member]]:
    groups: dict[str, list[Member]] = defaultdict(list)
    for beam in beams:
        if beam.continuous_group:
            groups[beam.continuous_group].append(beam)
    return dict(sorted(groups.items()))


def _sort_group_beams(group_beams: list[Member]) -> list[Member]:
    if not group_beams:
        return []
    ux, uy = _unit_vector(group_beams[0].start, group_beams[0].end)
    if ux < -TOL or (abs(ux) <= TOL and uy < -TOL):
        ux, uy = -ux, -uy
    return sorted(
        group_beams,
        key=lambda beam: min(
            beam.start.x * ux + beam.start.y * uy,
            beam.end.x * ux + beam.end.y * uy,
        ),
    )


def _drawing_bounds(beams: list[Member], columns: list[Member], grids: list[dict[str, Any]]) -> tuple[float, float, float, float]:
    xs: list[float] = []
    ys: list[float] = []
    for beam in beams:
        xs.extend([beam.start.x, beam.end.x])
        ys.extend([beam.start.y, beam.end.y])
    for column in columns:
        xs.append(column.start.x)
        ys.append(column.start.y)
    for grid in grids:
        for key in ("xa", "xb"):
            if grid[key] is not None:
                xs.append(grid[key])
        for key in ("ya", "yb"):
            if grid[key] is not None:
                ys.append(grid[key])
    if not xs or not ys:
        return (0.0, 0.0, 0.0, 0.0)
    return (min(xs), min(ys), max(xs), max(ys))


def draw_beam_vertical_sections(
    msp: Any,
    beams: list[Member],
    columns_by_point: dict[str, Member],
    origin: tuple[float, float],
    story_height: float,
) -> None:
    groups = _group_beams(beams)
    x0, y0 = origin
    current_y = y0

    msp.add_text(
        "Beam vertical sections / elevations",
        height=0.22,
        dxfattribs={"layer": "BEAM_VERTICAL_LABELS"},
    ).set_placement((x0, y0 + 0.45))

    for group_name, group_beams in groups.items():
        ordered = _sort_group_beams(group_beams)
        baseline_y = current_y
        cursor_x = x0
        max_depth = max((beam.section_data.d or beam.section_data.b or 0.3) for beam in ordered)
        ux, uy = _unit_vector(ordered[0].start, ordered[0].end)
        if ux < -TOL or (abs(ux) <= TOL and uy < -TOL):
            ux, uy = -ux, -uy

        msp.add_text(
            group_name,
            height=0.16,
            dxfattribs={"layer": "BEAM_VERTICAL_LABELS"},
        ).set_placement((x0 - 0.85, baseline_y + max_depth / 2.0))

        for index, beam in enumerate(ordered):
            depth = beam.section_data.d or beam.section_data.b or 0.3
            length = beam.length
            bottom = baseline_y
            top = baseline_y + depth
            p1 = (cursor_x, bottom)
            p2 = (cursor_x + length, bottom)
            p3 = (cursor_x + length, top)
            p4 = (cursor_x, top)
            msp.add_lwpolyline(
                [p1, p2, p3, p4, p1],
                dxfattribs={"layer": "BEAM_VERTICAL_SECTIONS"},
            )
            msp.add_text(
                f"{beam.name} {beam.section}",
                height=0.12,
                dxfattribs={"layer": "BEAM_VERTICAL_LABELS"},
            ).set_placement((cursor_x + 0.05, top + 0.07))

            if index == 0 and beam.start.name in columns_by_point:
                column = columns_by_point[beam.start.name]
                column_width = 2.0 * _column_half_extent_along(column, ux, uy)
                _draw_section_support(
                    msp,
                    cursor_x,
                    baseline_y,
                    max_depth,
                    column_width,
                    story_height,
                    column.name,
                )
            if beam.end.name in columns_by_point:
                column = columns_by_point[beam.end.name]
                column_width = 2.0 * _column_half_extent_along(column, ux, uy)
                _draw_section_support(
                    msp,
                    cursor_x + length,
                    baseline_y,
                    max_depth,
                    column_width,
                    story_height,
                    column.name,
                )

            cursor_x += length

        current_y -= story_height + max_depth + SECTION_SPACING


def _draw_section_support(
    msp: Any,
    x: float,
    baseline_y: float,
    beam_depth: float,
    column_width: float,
    story_height: float,
    label: str,
) -> None:
    half_width = column_width / 2.0
    bottom = baseline_y - story_height
    top = baseline_y + beam_depth
    msp.add_lwpolyline(
        [
            (x - half_width, bottom),
            (x + half_width, bottom),
            (x + half_width, top),
            (x - half_width, top),
            (x - half_width, bottom),
        ],
        dxfattribs={"layer": "BEAM_SECTION_SUPPORTS"},
    )
    msp.add_text(
        label,
        height=0.11,
        dxfattribs={"layer": "BEAM_VERTICAL_LABELS"},
    ).set_placement((x + half_width + 0.05, baseline_y - story_height / 2.0))



def write_story_dxf(
    output_path: Path,
    story: str,
    beams: list[Member],
    columns: list[Member],
    grids: list[dict[str, Any]],
    elevation: float | None,
    story_height: float,
) -> None:
    doc = ezdxf.new("R2010")
    doc.units = ezdxf.units.M
    _add_layers(doc)
    msp = doc.modelspace()
    _draw_grids(msp, grids)
    columns_by_point = _column_by_point(columns)

    for beam in beams:
        width = beam.section_data.b or beam.section_data.d or 0.3
        trimmed_start, trimmed_end = _trimmed_beam_endpoints(beam, columns_by_point)
        draw_parametric_beam(msp, beam, width, start_xy=trimmed_start, end_xy=trimmed_end)
        cx = (trimmed_start[0] + trimmed_end[0]) / 2.0
        cy = (trimmed_start[1] + trimmed_end[1]) / 2.0
        msp.add_text(
            f"{beam.name} {beam.section} {beam.continuous_group or ''}".strip(),
            height=0.13,
            dxfattribs={"layer": "BEAM_LABELS"},
        ).set_placement((cx + 0.05, cy + 0.05))

    for column in columns:
        draw_column(msp, column)

    _draw_continuous_groups(msp, beams)
    min_x, min_y, _max_x, _max_y = _drawing_bounds(beams, columns, grids)
    draw_beam_vertical_sections(
        msp,
        beams,
        columns_by_point,
        origin=(min_x, min_y - 2.0),
        story_height=story_height,
    )
    title = f"{story} ETABS beam/column geometry"
    if elevation is not None:
        title += f" | elevation {elevation:.3f} m"
    msp.add_text(title, height=0.25, dxfattribs={"layer": "INFO"}).set_placement((-1.2, -1.0))
    doc.saveas(output_path)


def write_csvs(out_dir: Path, beams: list[Member], columns: list[Member]) -> None:
    out_dir.mkdir(parents=True, exist_ok=True)
    member_fields = [
        "name",
        "story",
        "kind",
        "section",
        "continuous_group",
        "start_point",
        "end_point",
        "x1",
        "y1",
        "z1",
        "x2",
        "y2",
        "z2",
        "length_plan",
        "section_shape",
        "section_b",
        "section_d",
        "angle",
    ]
    with (out_dir / "story2_beams.csv").open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=member_fields)
        writer.writeheader()
        for beam in beams:
            writer.writerow(_member_row(beam))
    with (out_dir / "story2_columns.csv").open("w", newline="", encoding="utf-8") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=member_fields)
        writer.writeheader()
        for column in columns:
            writer.writerow(_member_row(column))


def _member_row(member: Member) -> dict[str, Any]:
    return {
        "name": member.name,
        "story": member.story,
        "kind": member.kind,
        "section": member.section,
        "continuous_group": member.continuous_group or "",
        "start_point": member.start.name,
        "end_point": member.end.name,
        "x1": member.start.x,
        "y1": member.start.y,
        "z1": member.start.z,
        "x2": member.end.x,
        "y2": member.end.y,
        "z2": member.end.z,
        "length_plan": member.length,
        "section_shape": member.section_data.shape,
        "section_b": member.section_data.b,
        "section_d": member.section_data.d,
        "angle": member.angle,
    }


def write_summary(
    out_dir: Path,
    story: str,
    beams: list[Member],
    columns: list[Member],
    elevation: float | None,
    story_height: float,
) -> None:
    groups: dict[str, list[str]] = defaultdict(list)
    for beam in beams:
        if beam.continuous_group:
            groups[beam.continuous_group].append(beam.name)
    summary = {
        "story": story,
        "elevation_m": elevation,
        "story_height_m": story_height,
        "beam_count": len(beams),
        "column_count": len(columns),
        "continuous_group_count": len(groups),
        "continuous_groups": dict(sorted(groups.items())),
    }
    (out_dir / "story2_summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8"
    )


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Extract ETABS story beam/column geometry and write a DXF plan."
    )
    parser.add_argument("--etabs", default="9.7.4/MadarD.$ET", help="ETABS text model file.")
    parser.add_argument("--story", default="STORY2", help="Story name to export.")
    parser.add_argument("--out-dir", default="etabs-output", help="Output directory.")
    args = parser.parse_args()

    etabs_path = Path(args.etabs)
    out_dir = Path(args.out_dir)
    model = parse_etabs_text(etabs_path)
    beams, columns = build_story_members(model, args.story)
    elevations = story_elevations(model["stories"])
    heights = story_heights(model["stories"])
    elevation = elevations.get(args.story)
    height = heights.get(args.story, 3.0)

    out_dir.mkdir(parents=True, exist_ok=True)
    dxf_path = out_dir / f"{args.story.lower()}_beams_columns.dxf"
    write_story_dxf(dxf_path, args.story, beams, columns, model["grids"], elevation, height)
    write_csvs(out_dir, beams, columns)
    write_summary(out_dir, args.story, beams, columns, elevation, height)

    print(f"Read: {etabs_path}")
    print(f"Story: {args.story}")
    print(f"Elevation: {elevation if elevation is not None else 'unknown'}")
    print(f"Story height: {height}")
    print(f"Beams: {len(beams)}")
    print(f"Columns: {len(columns)}")
    print(f"DXF: {dxf_path}")
    print(f"CSV/JSON: {out_dir}")


if __name__ == "__main__":
    main()
