"""Independently audit paired tuning evidence without opening a simulator."""

import argparse
import csv
import json
import math
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from statistics import mean

from sim.adaptive_study import CAL, CAP, CHECK, FLOOR, LANES, RED, YELLOW
from sim.review_baseline import complete, digest, routes


def require(flag, message):
    if not flag:
        raise ValueError(message)


def read_csv(path):
    with path.open(encoding="utf8") as f:
        return list(csv.DictReader(f))


def compare(rows, selected):
    expected = {(s, p) for s in CHECK for p in ("adaptive", selected, "replay", "priority")}
    require(expected <= rows.keys(), "missing comparison cell")
    require(all(rows[k]["valid"] for k in expected), "invalid comparison cell")
    report = {}
    for policy in sorted({p for _, p in rows}):
        pairs = [(rows[s, "adaptive"], rows[s, policy]) for s in CHECK]
        if not all(x["valid"] and y["valid"] for x, y in pairs):
            report[policy] = {"valid": False}
            continue
        report[policy] = {}
        for metric in ("timeLoss", "waiting", "depart_delay"):
            deltas = [x[metric] - y[metric] for x, y in pairs]
            report[policy][metric] = {
                "mean": mean(y[metric] for _, y in pairs),
                "adaptive_minus_comparator": deltas,
                "paired_mean": mean(deltas),
                "lower_on": [s for s, d in zip(CHECK, deltas, strict=True) if d < 0],
                "higher_on": [s for s, d in zip(CHECK, deltas, strict=True) if d > 0],
            }
    return report


def verify(root):
    design = json.loads((root / "design.json").read_bytes())["plans"]
    selection = json.loads((root / "selection.json").read_bytes())
    require(set(design) == {"equal", "short", "matched", "flow", "flow_short", "flow_long"},
            "static plan inventory mismatch")
    expected = {(s, p) for s in CAL + CHECK for p in (*design, "priority", "adaptive")}
    expected.update((s, "replay") for s in CHECK)
    index = read_csv(root / "matrix.csv")
    require(len(index) == len(expected), "matrix size mismatch")
    cells, bad, decisions, duration = {}, [], Counter(), []
    for row in index:
        seed, policy = int(row["seed"]), row["policy"]
        key = seed, policy
        require(key in expected and key not in cells, "duplicate or unexpected cell")
        folder = root / f"{seed}-{policy}"
        tripfile = folder / "tripinfo.xml"
        require(digest(tripfile) == row["trips_sha256"], "trip digest mismatch")
        require(digest(routes(seed)) == row["route_sha256"], "demand digest mismatch")
        last = ET.parse(folder / "summary.xml").getroot()[-1].attrib
        trips = ET.parse(tripfile).findall("tripinfo")
        valid = (
            complete(last)
            and Counter(t.get("id") for t in trips) == Counter(map(str, range(450)))
            and all(float(t.get("arrival")) >= 0 for t in trips)
        )
        require(row["valid"] == str(valid) and row["teleports"] == last["teleports"]
                and row["collisions"] == last["collisions"], "invalid outcome")
        if not valid:
            bad.append([seed, policy, int(last["teleports"])])
        cell = cells[key] = {"valid": valid}
        for field, name in (("waitingTime", "waiting"), ("timeLoss", "timeLoss"),
                            ("departDelay", "depart_delay")):
            cell[name] = mean(float(t.get(field)) for t in trips)
            require(math.isclose(float(row[name]), cell[name], abs_tol=1e-8), "metric mismatch")
        if policy == "priority":
            continue
        periods = read_csv(folder / "periods.csv")
        end = 0
        for i, period in enumerate(periods):
            length = int(period["duration"])
            require(int(period["phase"]) == i % 9 and int(period["start"]) == end,
                    "unexpected phase order")
            end += length
            if i % 3:
                require(length == (YELLOW if i % 3 == 1 else RED), "clearance violation")
            elif policy in design:
                require(length == design[policy][(i % 9) // 3], "static split mismatch")
            else:
                require(FLOOR <= length <= CAP, "actuation outside limits")
                if policy == "adaptive":
                    duration.append(length)
        require(1800 - CAP <= end <= 1800, "truncated phases")
        if policy == "replay":
            source = CAL[CHECK.index(seed)]
            require(periods == read_csv(root / f"{source}-adaptive/periods.csv"),
                    "replay does not match calibration schedule")
        if policy == "adaptive":
            for obs in read_csv(folder / "decisions.csv"):
                counts = [int(obs[lane]) for lane in LANES]
                served = counts.pop(int(obs["phase"]) // 3)
                if obs["reason"] == "gap_out":
                    require(not served and max(counts) > 0, "false gap out")
                if obs["reason"] == "extend":
                    require(served > 0 and max(counts) <= served + 1, "false extension")
                decisions[obs["reason"]] += 1
    scores = {p: mean(cells[s, p]["timeLoss"] for s in CAL) for p in design
              if all(cells[s, p]["valid"] for s in CAL)}
    winner = min(scores, key=scores.get)
    require(winner == selection["selected"], "static plan selection mismatch")
    require(decisions["extend"] and decisions["gap_out"] and len(set(duration)) > 1,
            "no demonstrated actuation")
    return dict(cells=len(cells), invalid=bad, selected=winner, scores=scores,
                decisions=decisions, green_duration_range=[min(duration), max(duration)],
                comparison=compare(cells, winner))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("study", type=Path)
    result = verify(parser.parse_args().study)
    print(json.dumps(result, indent=2))
    raise SystemExit(1 if result["invalid"] else 0)
