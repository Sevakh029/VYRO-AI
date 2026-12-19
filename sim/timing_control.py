"""Measure whether a static timing program reproduces the one-green controller.

This is a negative control for review. It does not select or change a baseline.
"""

import argparse
import csv
import json
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

from vyro_controller.seeds import TUNING_SEEDS

from sim.review_baseline import SIGNALS, complete, digest, routes, topology
from sim.tripinfo_to_metrics import summarize_tripinfo


def fixed_cycle(records, extra_step):
    if extra_step not in (0, 1):
        raise ValueError("Only the source minimum and the one-step boundary are specified")
    result = ET.Element("additional")
    for row in records:
        if row["valid_phase_indices"] != [0] or [p["state"] for p in row["phases"]] != [
            "GG",
            "yy",
            "rr",
        ]:
            raise ValueError("The timing control is specific to a single joint green")
        logic = ET.SubElement(
            result,
            "tlLogic",
            id=row["signal_id"],
            type="static",
            programID="timing_control",
            offset="0",
        )
        for phase in row["phases"]:
            duration = phase["duration_s"]
            if phase["index"] == 0:
                duration = phase.get("minimum_green_s", phase.get("min_green_s", duration))
                duration += extra_step
            ET.SubElement(logic, "phase", state=phase["state"], duration=str(duration))
    return ET.ElementTree(result)


def population(path):
    rows = ET.parse(path).findall("tripinfo")
    table = {
        trip.attrib["id"]: tuple(
            float(trip.attrib[k])
            for k in ("depart", "arrival", "duration", "waitingTime", "timeLoss", "routeLength")
        )
        for trip in rows
    }
    if len(rows) != 450 or set(table) != {str(i) for i in range(450)}:
        raise ValueError("Timing control requires 450 matching trip IDs")
    return table


def compare(directory):
    trial = json.loads((directory / "review.json").read_bytes())
    net = directory / "geometry/candidate.net.xml"
    if digest(net) != trial["candidate_sha256"] or digest(SIGNALS) != trial["inputs"][SIGNALS.name]:
        raise ValueError("Trial network or phase records changed")
    records = json.loads(SIGNALS.read_bytes())
    observed = {
        r["seed"]: r
        for r in trial["runs"]
        if r["policy"] == "vyro" and r["network"] == "candidate" and r["valid"]
    }
    if set(observed) != set(TUNING_SEEDS):
        raise ValueError("Incomplete diagnostic candidate")
    out = directory / "timing-control"
    out.mkdir(exist_ok=False)
    with (out / "controls.csv").open("x", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(
            [
                "extra_step",
                "seed",
                "clean",
                "teleports",
                "collisions",
                "matching_trips",
                "waiting",
                "timeLoss",
                "duration",
                "arrived",
                "sha256",
            ]
        )
        for extra in (0, 1):
            plan = out / f"static-{extra}.add.xml"
            fixed_cycle(records, extra).write(plan)
            topology(network=net, plan=plan)
            for seed in TUNING_SEEDS:
                source = directory / f"candidate-{seed}-vyro/tripinfo.xml"
                if (
                    digest(routes(seed)) != trial["inputs"][routes(seed).name]
                    or digest(source) != observed[seed]["trip_sha256"]
                ):
                    raise ValueError("Source routes or trip data changed")
                folder = out / f"static-{extra}-{seed}"
                folder.mkdir()
                summary = folder / "summary.xml"
                trips = folder / "tripinfo.xml"
                with (folder / "sumo.log").open("w") as log:
                    subprocess.run(
                        [
                            "sumo",
                            "-n",
                            str(net),
                            "-r",
                            str(routes(seed)),
                            "-a",
                            str(plan),
                            "--seed",
                            str(seed),
                            "--end",
                            "1800",
                            "--no-step-log",
                            "--summary-output",
                            str(summary),
                            "--tripinfo-output",
                            str(trips),
                        ],
                        check=True,
                        stdout=log,
                        stderr=subprocess.STDOUT,
                    )
                final = ET.parse(summary).getroot()[-1].attrib
                clean = complete(final)
                matched = ""
                if clean:
                    measured = population(trips)
                    matched = sum(measured[k] == v for k, v in population(source).items())
                stats = summarize_tripinfo(trips)
                writer.writerow(
                    [
                        extra,
                        seed,
                        clean,
                        final["teleports"],
                        final["collisions"],
                        matched,
                        stats["waiting"],
                        stats["timeLoss"],
                        stats["duration"],
                        stats["arrived"],
                        digest(trips),
                    ]
                )
                stream.flush()
                print(extra, seed, clean, matched, flush=True)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trial", type=Path)
    compare(parser.parse_args().trial)
