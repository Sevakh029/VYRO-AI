"""Measure normal-run approach entries from a one-second SUMO FCD trace.

This is an offline evaluation tool. Controller code must not import this module.
"""

from __future__ import annotations

import argparse
import json
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path

from sim.webster_demands_from_sqlite import _phase_edges


def measure(fcd_file: Path, signals_file: Path, seconds: int = 900) -> list[dict]:
    """Apply the SQLite entry definition using simulation time, independent of pacing."""
    if seconds <= 0:
        raise ValueError("Duration must be positive")
    records = json.loads(signals_file.read_text(encoding="utf-8"))
    previous: dict[str, str] = {}
    counts: Counter[str] = Counter()
    frames = 0
    observed = False
    for _, frame in ET.iterparse(fcd_file):
        if frame.tag != "timestep":
            continue
        if frames == seconds:
            break
        if float(frame.attrib["time"]) != frames:
            raise ValueError("Expected consecutive one-second frames starting at zero")
        current = {}
        for vehicle in frame.findall("vehicle"):
            key = vehicle.attrib["id"]
            edge, _, lane = vehicle.attrib["lane"].rpartition("_")
            if key in current or not key or not edge or not lane.isdigit():
                raise ValueError("Missing lane or invalid vehicle identity")
            if key in previous and previous[key] != edge:
                counts[edge] += 1
            current[key] = edge
            observed = True
        previous = current
        frames += 1
        frame.clear()
    if frames != seconds or not observed:
        raise ValueError("Incomplete or empty FCD window")
    output = []
    seen = set()
    for record in records:
        signal = record["signal_id"]
        if not signal or signal in seen:
            raise ValueError("Missing or duplicate signal ID")
        seen.add(signal)
        for phase, edges in _phase_edges(record).items():
            output.append(
                {
                    "traffic_light_id": signal,
                    "program_id": record.get("program_id", "0"),
                    "phase_index": phase,
                    "flow_veh_per_hour": sum(counts[e] for e in edges) * 3600 / seconds,
                }
            )
    if not output:
        raise ValueError("No configured approaches")
    return output


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("trace", type=Path)
    parser.add_argument("output", type=Path)
    parser.add_argument("--signals", type=Path, default=Path("sim/signals.json"))
    args = parser.parse_args()
    demands = measure(args.trace, args.signals)
    with args.output.open("x", encoding="utf-8") as stream:
        stream.write(json.dumps(demands, indent=2) + "\n")


if __name__ == "__main__":
    main()
