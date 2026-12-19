"""Validate the full normal tuning matrix against raw SUMO evidence before display."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import statistics
import xml.etree.ElementTree as ET
from pathlib import Path

from vyro_controller.seeds import TUNING_SEEDS

from sim.experiment_runner import EXPERIMENT_SOURCES, git_revision
from sim.route_checks import check_routes
from sim.tripinfo_to_metrics import METRIC_FIELDS, summarize_tripinfo

ROOT = Path(__file__).resolve().parents[1]
POLICIES = ("fixed", "vyro")
INPUTS = {
    "network": ROOT / "sim/net/yerevan_v0.net.xml",
    "signals": ROOT / "sim/signals.json",
    "additional_files": ROOT / "sim/plans/yerevan_v0_webster.add.xml",
}


def sha(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def read_csv(path: Path) -> list[dict[str, str]]:
    with path.open(encoding="utf-8-sig", newline="") as stream:
        reader = csv.DictReader(stream)
        fields = reader.fieldnames or []
        if not fields or len(fields) != len(set(fields)):
            raise ValueError(f"Missing or duplicate columns in {path}")
        return list(reader)


def check_metrics(actual: dict, expected: dict, context: str) -> None:
    for name, value in expected.items():
        if not math.isclose(float(actual[name]), float(value), rel_tol=0, abs_tol=1e-9):
            raise ValueError(f"{context} does not match raw evidence for {name}")


def verify(directory: Path) -> dict:
    rows = read_csv(directory / "matrix.csv")
    expected = {(policy, seed) for policy in POLICIES for seed in TUNING_SEEDS}
    seen = set()
    revisions = set()
    routes = {}
    for row in rows:
        policy, seed = row["policy"], int(row["seed"])
        key = policy, seed
        if row["scenario"] != "normal" or key not in expected or key in seen:
            raise ValueError(f"Unexpected or duplicate matrix cell {key}")
        seen.add(key)
        name = f"normal_{policy}_seed{seed}"
        run = directory / name
        meta = json.loads((run / "run.json").read_text(encoding="utf-8"))
        completion = json.loads((run / "completion.json").read_text(encoding="utf-8"))
        if (meta["policy"], meta["seed"], meta["scenario"], meta["end_s"], meta["run_id"]) != (
            policy,
            seed,
            "normal",
            1800,
            name,
        ) or meta["completion_evidence"] != completion:
            raise ValueError(f"Wrong run identity, horizon or completion record for {name}")
        revisions.add(meta["git_revision"])
        route = directory / "routes" / f"normal_seed{seed}.rou.xml"
        for label, path in {**INPUTS, "routes": route}.items():
            if sha(path) != meta["input_sha256"][label]:
                raise ValueError(f"Input mismatch for {name} {label}")
        if seed not in routes:
            check_routes(route, INPUTS["network"], count=450, period=2.0,
                         trips=route.with_suffix(".trips.xml"))
        routes[seed] = sha(route)
        sources = meta["source_sha256"]
        if set(EXPERIMENT_SOURCES) != set(sources):
            raise ValueError(f"Incomplete source manifest for {name}")
        for source, digest in sources.items():
            path = (ROOT / source.replace("\\", "/")).resolve()
            if not path.is_relative_to(ROOT) or path.suffix != ".py" or sha(path) != digest:
                raise ValueError(f"Source mismatch for {name} {source}")
        for xml in ("summary", "tripinfo"):
            if sha(run / f"{xml}.xml") != completion[f"{xml}_sha256"]:
                raise ValueError(f"Checksum mismatch for {name} {xml}")
        final = ET.parse(run / "summary.xml").getroot()[-1]
        trips = ET.parse(run / "tripinfo.xml").getroot().findall("tripinfo")
        demand = ET.parse(route).getroot().findall("vehicle")
        ids = {v.attrib["id"] for v in demand}
        if (
            len(ids) != 450
            or len(demand) != len(ids)
            or len(trips) != len(ids)
            or {t.attrib["id"] for t in trips} != ids
        ):
            raise ValueError(f"Unmatched vehicle identities for {name}")
        required = dict(
            loaded=len(ids),
            inserted=len(ids),
            ended=len(ids),
            running=0,
            waiting=0,
            teleports=0,
            collisions=0,
        )
        if (
            float(final.attrib["time"]) != 1799
            or int(final.attrib["arrived"]) != 450
            or int(final.attrib["discarded"]) != 0
            or completion["summary"] != required
            or any(int(final.attrib[k]) != v for k, v in required.items())
            or any(not 0 <= float(t.attrib["arrival"]) < 1800 for t in trips)
        ):
            raise ValueError(f"Unfinished or invalid simulation in {name}")
        raw = summarize_tripinfo(run / "tripinfo.xml")
        stored = read_csv(run / "metrics.csv")
        if len(stored) != 1:
            raise ValueError(f"Expected one metrics row in {name}")
        check_metrics(stored[0], raw, name)
        check_metrics(row, raw, name)

    if seen != expected or len(revisions) != 1:
        raise ValueError("Incomplete matrix or mixed revisions")
    if revisions != {git_revision(ROOT)}:
        raise ValueError("Evidence revision differs from checkout")
    groups = read_csv(directory / "aggregate.csv")
    if len(groups) != 2 or {r["policy"] for r in groups} != set(POLICIES):
        raise ValueError("Aggregate must contain exactly both policies")
    for group in groups:
        if group["scenario"] != "normal":
            raise ValueError("Aggregate must contain normal demand only")
        for field in METRIC_FIELDS[:2]:
            values = [float(r[field]) for r in rows if r["policy"] == group["policy"]]
            check_metrics(
                group,
                {
                    field + "_mean": statistics.mean(values),
                    field + "_std": statistics.pstdev(values),
                },
                field,
            )
    return {
        "cells": len(seen),
        "trips": sum(int(float(r["arrived"])) for r in rows),
        "matrix_sha256": sha(directory / "matrix.csv"),
        "revision": revisions.pop(),
        "route_sha256": routes,
        "aggregates": groups,
    }


def check_tuning_notes(rows: list[dict[str, str]], notes: str) -> None:
    """Match both published summary tables and the full-run demo seed to the CSV."""
    indexed = {(r["policy"], int(r["seed"])): r for r in rows}
    expected = []
    for seeds, deviation in (
        (range(100, 105), statistics.stdev),
        (range(100, 110), statistics.pstdev),
    ):
        for policy in POLICIES:
            columns = [policy.title() if policy == "fixed" else "VYRO"]
            for metric in ("waiting", "timeLoss"):
                values = [float(indexed[policy, seed][metric]) for seed in seeds]
                columns.append(f"{statistics.mean(values):.4f} \u00b1 {deviation(values):.4f}")
            expected.append("| " + " | ".join(columns) + " |")
    demo = [
        f"{float(indexed[policy, 102][metric]):.4f} s"
        for metric in ("waiting", "timeLoss")
        for policy in POLICIES
    ]
    expected.insert(2, "| 102 | " + " | ".join(demo) + " |")
    actual = [
        line.strip() for line in notes.splitlines()
        if line.strip().startswith(("| Fixed |", "| VYRO |", "| 102 |"))
    ]
    if actual != expected:
        raise ValueError(f"Tuning notes disagree with the verified matrix. Expected {expected}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--dashboard", action="store_true")
    parser.add_argument("--check-docs", action="store_true")
    args = parser.parse_args()
    report = verify(args.directory)
    if args.check_docs:
        matrix = args.directory / "matrix.csv"
        check_tuning_notes(
            read_csv(matrix), (ROOT / "docs/tuning_D07.md").read_text(encoding="utf-8")
        )
        if sha(matrix) != report["matrix_sha256"]:
            raise ValueError("Matrix changed during documentation verification")
        report["tuning_tables_checked"] = 3
    if args.dashboard:
        target = ROOT / "dashboard/public/mvp-verified.csv"
        temp = target.with_suffix(".tmp")
        data = (args.directory / "matrix.csv").read_bytes()
        if hashlib.sha256(data).hexdigest() != report["matrix_sha256"]:
            raise ValueError("Matrix changed during verification")
        temp.write_bytes(data)
        temp.replace(target)
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
