"""Compare the 600-second presentation window with an independently drained run."""

from __future__ import annotations

import argparse
import json
import math
import xml.etree.ElementTree as ET
from pathlib import Path
from statistics import mean

from sim.experiment_runner import EXPERIMENT_SOURCES, git_revision
from sim.route_checks import check_routes
from sim.tripinfo_to_metrics import TRIPINFO_FIELDS
from sim.verify_mvp import INPUTS, ROOT, sha

HORIZON = 600


def demo_reference(root: Path, revision: str) -> Path:
    """Prefer a fresh independent reference without replacing historical evidence."""
    base = root / "results/demo-reference"
    name = "normal_vyro_seed102"
    current = base / revision / name
    return current if current.exists() else base / name


def vehicles(path: Path) -> dict[str, tuple[float, str]]:
    result = {}
    for vehicle in ET.parse(path).getroot().findall("vehicle"):
        key = vehicle.attrib["id"]
        route = vehicle.find("route")
        if key in result or route is None:
            raise ValueError("Duplicate vehicle or missing route")
        result[key] = (float(vehicle.attrib["depart"]), route.attrib["edges"])
    if len(result) != 300:
        raise ValueError("Expected 300 demo vehicles")
    return result


def window(path: Path, *, live: bool) -> dict[str, dict[str, float]]:
    rows = {}
    seen = set()
    for trip in ET.parse(path).getroot().findall("tripinfo"):
        key = trip.attrib["id"]
        if key in seen:
            raise ValueError("Duplicate trip")
        seen.add(key)
        values = {
            field: float(trip.attrib[field]) for field in ("arrival", *TRIPINFO_FIELDS.values())
        }
        if any(not math.isfinite(v) or v < 0 for v in values.values()):
            raise ValueError("Invalid or unfinished trip")
        if values["arrival"] < HORIZON:
            rows[key] = values
        elif live:
            raise ValueError("Live trip outside presentation window")
    if not rows:
        raise ValueError("No matching arrivals")
    return rows


def compare(reference: Path, reference_routes: Path, live_routes: Path, tripinfo: Path) -> dict:
    meta = json.loads((reference / "run.json").read_text(encoding="utf-8"))
    if (meta["scenario"], meta["seed"], meta["policy"], meta["end_s"]) != (
        "normal",
        102,
        "vyro",
        1800,
    ):
        raise ValueError("Incorrect reference configuration")
    if meta.get("git_revision") != git_revision(ROOT) or meta.get("source_sha256") != {
        key: sha(ROOT / key) for key in EXPERIMENT_SOURCES
    }:
        raise ValueError("Reference source or revision mismatch")
    completion = json.loads((reference / "completion.json").read_text(encoding="utf-8"))
    if completion != meta["completion_evidence"] or (
        sha(reference / "summary.xml") != completion["summary_sha256"]
    ):
        raise ValueError("Invalid reference completion record")
    last = ET.parse(reference / "summary.xml").getroot()[-1]
    required = dict(loaded=300, inserted=300, ended=300, running=0, waiting=0,
                    teleports=0, collisions=0)
    if completion["summary"] != required or any(
        int(last.attrib[key]) != value for key, value in required.items()
    ):
        raise ValueError("Reference did not drain cleanly")
    for key, path in {**INPUTS, "routes": reference_routes}.items():
        if sha(path) != meta["input_sha256"][key]:
            raise ValueError(f"Reference input mismatch for {key}")
    check_routes(live_routes, INPUTS["network"], count=300, period=2.0,
                 trips=live_routes.with_suffix(".trips.xml"))
    demand = vehicles(reference_routes)
    if vehicles(live_routes) != demand:
        raise ValueError("Live and reference routes differ")
    raw = reference / "tripinfo.xml"
    if sha(raw) != meta["completion_evidence"]["tripinfo_sha256"]:
        raise ValueError("Invalid reference checksum")
    trips = ET.parse(raw).getroot().findall("tripinfo")
    if {t.attrib["id"] for t in trips} != set(demand) or any(
        float(t.attrib["arrival"]) >= meta["end_s"] for t in trips
    ):
        raise ValueError("Incomplete reference")
    expected, actual = window(raw, live=False), window(tripinfo, live=True)
    if expected.keys() != actual.keys():
        raise ValueError(f"Arrival IDs differ, expected {len(expected)}, got {len(actual)}")
    for vehicle, values in expected.items():
        for key, value in values.items():
            if abs(actual[vehicle][key] - value) > 1e-9:
                raise ValueError(f"Vehicle {vehicle} differs for {key}")
    return {
        "arrived": len(actual),
        "window_end_exclusive": HORIZON,
        "live_sha256": sha(tripinfo),
        "reference_sha256": sha(raw),
        **{
            key: mean(row[field] for row in actual.values())
            for key, field in TRIPINFO_FIELDS.items()
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("reference", "reference_routes", "live_routes", "tripinfo"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(json.dumps(compare(**vars(args)), indent=2))


if __name__ == "__main__":
    main()
