from __future__ import annotations

import argparse
import csv
import json
from collections import Counter
from pathlib import Path
from typing import Any

import ezdxf


ENTITY_CSV_FIELDS = [
    "handle",
    "type",
    "layer",
    "color",
    "linetype",
    "block_name",
    "text",
    "x",
    "y",
    "z",
    "x2",
    "y2",
    "z2",
    "radius",
    "vertex_count",
]


def _clean_text(value: str) -> str:
    text = " ".join(value.replace("\\P", " ").split())
    return text.encode("utf-8", errors="replace").decode("utf-8")


def _safe_str(value: Any) -> str:
    return str(value).encode("utf-8", errors="replace").decode("utf-8")


def _point_data(point: Any) -> dict[str, float]:
    return {"x": float(point.x), "y": float(point.y), "z": float(point.z)}


def _polyline_points(entity: Any) -> list[dict[str, float]]:
    return [
        {"x": float(point[0]), "y": float(point[1]), "z": 0.0}
        for point in entity.get_points("xy")
    ]


def _entity_record(entity: Any) -> dict[str, Any]:
    entity_type = entity.dxftype()
    record: dict[str, Any] = {
        "handle": entity.dxf.handle,
        "type": entity_type,
        "layer": _safe_str(entity.dxf.layer) if entity.dxf.hasattr("layer") else "<no layer>",
        "color": entity.dxf.color if entity.dxf.hasattr("color") else None,
        "linetype": _safe_str(entity.dxf.linetype) if entity.dxf.hasattr("linetype") else None,
        "block_name": None,
        "text": None,
        "geometry": {},
    }

    geometry = record["geometry"]
    if entity_type == "LINE":
        geometry["start"] = _point_data(entity.dxf.start)
        geometry["end"] = _point_data(entity.dxf.end)
    elif entity_type == "LWPOLYLINE":
        points = _polyline_points(entity)
        geometry["points"] = points
        geometry["closed"] = bool(entity.closed)
        geometry["vertex_count"] = len(points)
    elif entity_type == "CIRCLE":
        geometry["center"] = _point_data(entity.dxf.center)
        geometry["radius"] = float(entity.dxf.radius)
    elif entity_type == "ARC":
        geometry["center"] = _point_data(entity.dxf.center)
        geometry["radius"] = float(entity.dxf.radius)
        geometry["start_angle"] = float(entity.dxf.start_angle)
        geometry["end_angle"] = float(entity.dxf.end_angle)
    elif entity_type == "INSERT":
        record["block_name"] = _safe_str(entity.dxf.name)
        geometry["insert"] = _point_data(entity.dxf.insert)
        geometry["rotation"] = float(entity.dxf.rotation) if entity.dxf.hasattr("rotation") else 0.0
        geometry["scale"] = {
            "x": float(entity.dxf.xscale) if entity.dxf.hasattr("xscale") else 1.0,
            "y": float(entity.dxf.yscale) if entity.dxf.hasattr("yscale") else 1.0,
            "z": float(entity.dxf.zscale) if entity.dxf.hasattr("zscale") else 1.0,
        }
    elif entity_type == "TEXT":
        record["text"] = _clean_text(entity.dxf.text)
        geometry["insert"] = _point_data(entity.dxf.insert)
        geometry["height"] = float(entity.dxf.height) if entity.dxf.hasattr("height") else None
        geometry["rotation"] = float(entity.dxf.rotation) if entity.dxf.hasattr("rotation") else 0.0
    elif entity_type == "MTEXT":
        record["text"] = _clean_text(entity.text)
        geometry["insert"] = _point_data(entity.dxf.insert)
        geometry["char_height"] = (
            float(entity.dxf.char_height) if entity.dxf.hasattr("char_height") else None
        )
        geometry["rotation"] = float(entity.dxf.rotation) if entity.dxf.hasattr("rotation") else 0.0
    elif entity_type == "DIMENSION":
        record["text"] = _clean_text(entity.dxf.text) if entity.dxf.hasattr("text") else None
        geometry["definition_point"] = (
            _point_data(entity.dxf.defpoint) if entity.dxf.hasattr("defpoint") else None
        )
        geometry["measurement"] = float(entity.get_measurement())
    elif entity.dxf.hasattr("insert"):
        geometry["insert"] = _point_data(entity.dxf.insert)

    return record


def _csv_row(record: dict[str, Any]) -> dict[str, Any]:
    geometry = record["geometry"]
    row = {field: "" for field in ENTITY_CSV_FIELDS}
    row.update(
        {
            "handle": record["handle"],
            "type": record["type"],
            "layer": record["layer"],
            "color": record["color"],
            "linetype": record["linetype"],
            "block_name": record["block_name"] or "",
            "text": record["text"] or "",
        }
    )

    point = geometry.get("insert") or geometry.get("center") or geometry.get("start")
    if point:
        row.update({"x": point["x"], "y": point["y"], "z": point["z"]})

    end = geometry.get("end")
    if end:
        row.update({"x2": end["x"], "y2": end["y"], "z2": end["z"]})

    if "radius" in geometry:
        row["radius"] = geometry["radius"]
    if "vertex_count" in geometry:
        row["vertex_count"] = geometry["vertex_count"]

    return row


def _write_count_csv(path: Path, rows: list[tuple[str, int]], key_name: str) -> None:
    with path.open("w", newline="", encoding="utf-8", errors="replace") as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=[key_name, "count"])
        writer.writeheader()
        for key, count in rows:
            writer.writerow({key_name: key, "count": count})


def read_dxf(path: Path, sample_limit: int, out_dir: Path) -> None:
    doc = ezdxf.readfile(path)
    modelspace = doc.modelspace()

    entity_types: Counter[str] = Counter()
    layers: Counter[str] = Counter()
    block_refs: Counter[str] = Counter()
    text_samples: list[dict[str, str]] = []
    records: list[dict[str, Any]] = []

    for entity in modelspace:
        record = _entity_record(entity)
        records.append(record)

        entity_type = record["type"]
        layer = record["layer"]
        entity_types[entity_type] += 1
        layers[layer] += 1

        if record["block_name"]:
            block_refs[record["block_name"]] += 1
        if record["text"] and len(text_samples) < sample_limit:
            text_samples.append(
                {
                    "handle": record["handle"],
                    "type": entity_type,
                    "layer": layer,
                    "text": record["text"],
                }
            )

    out_dir.mkdir(parents=True, exist_ok=True)
    summary = {
        "file": str(path),
        "dxf_version": doc.dxfversion,
        "modelspace_entities": sum(entity_types.values()),
        "layouts": len(doc.layouts),
        "layers": len(doc.layers),
        "blocks": len(doc.blocks),
        "insunits": doc.header.get("$INSUNITS", "not set"),
        "entity_types": dict(entity_types.most_common()),
        "top_layers": dict(layers.most_common(20)),
        "top_block_references": dict(block_refs.most_common(20)),
        "text_samples": text_samples,
    }

    (out_dir / "summary.json").write_text(
        json.dumps(summary, indent=2, ensure_ascii=False), encoding="utf-8", errors="replace"
    )
    _write_count_csv(out_dir / "entity_types.csv", entity_types.most_common(), "entity_type")
    _write_count_csv(out_dir / "layers.csv", layers.most_common(), "layer")
    _write_count_csv(out_dir / "block_references.csv", block_refs.most_common(), "block_name")

    with (out_dir / "entities.csv").open(
        "w", newline="", encoding="utf-8", errors="replace"
    ) as csv_file:
        writer = csv.DictWriter(csv_file, fieldnames=ENTITY_CSV_FIELDS)
        writer.writeheader()
        for record in records:
            writer.writerow(_csv_row(record))

    with (out_dir / "entities.jsonl").open(
        "w", encoding="utf-8", errors="replace"
    ) as jsonl_file:
        for record in records:
            jsonl_file.write(json.dumps(record, ensure_ascii=False) + "\n")

    with (out_dir / "texts.csv").open(
        "w", newline="", encoding="utf-8", errors="replace"
    ) as csv_file:
        fieldnames = ["handle", "type", "layer", "text", "x", "y", "z"]
        writer = csv.DictWriter(csv_file, fieldnames=fieldnames)
        writer.writeheader()
        for record in records:
            if not record["text"]:
                continue
            insert = record["geometry"].get("insert") or {}
            writer.writerow(
                {
                    "handle": record["handle"],
                    "type": record["type"],
                    "layer": record["layer"],
                    "text": record["text"],
                    "x": insert.get("x", ""),
                    "y": insert.get("y", ""),
                    "z": insert.get("z", ""),
                }
            )

    print(f"File: {path}")
    print(f"DXF version: {doc.dxfversion}")
    print(f"Modelspace entities: {sum(entity_types.values())}")
    print(f"Layouts: {len(doc.layouts)}")
    print(f"Layers: {len(doc.layers)}")
    print(f"Blocks: {len(doc.blocks)}")
    print(f"INSUNITS: {doc.header.get('$INSUNITS', 'not set')}")

    print("\nEntity types:")
    for name, count in entity_types.most_common():
        print(f"  {name}: {count}")

    print("\nTop layers:")
    for name, count in layers.most_common(20):
        print(f"  {name}: {count}")

    print("\nTop block references:")
    for name, count in block_refs.most_common(20):
        print(f"  {name}: {count}")

    print("\nText samples:")
    for sample in text_samples:
        print(f"  [{sample['layer']}] {sample['text'][:180]}")

    print(f"\nSaved parsed output to: {out_dir}")
    print("  summary.json")
    print("  entities.csv")
    print("  entities.jsonl")
    print("  texts.csv")
    print("  entity_types.csv")
    print("  layers.csv")
    print("  block_references.csv")


def main() -> None:
    parser = argparse.ArgumentParser(description="Read and summarize a DXF file.")
    parser.add_argument(
        "path",
        nargs="?",
        default="STR-01-Rev2.dxf",
        help="DXF file path, default: STR-01-Rev2.dxf",
    )
    parser.add_argument(
        "--samples",
        type=int,
        default=20,
        help="Number of TEXT/MTEXT samples to print.",
    )
    parser.add_argument(
        "--out",
        default="dxf-output",
        help="Directory for parsed JSON/CSV output.",
    )
    args = parser.parse_args()

    read_dxf(Path(args.path), args.samples, Path(args.out))


if __name__ == "__main__":
    main()
