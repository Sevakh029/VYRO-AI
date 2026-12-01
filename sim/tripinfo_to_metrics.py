"""Summarize SUMO tripinfo XML into a run-level metrics CSV."""

import argparse
import csv
import math
import xml.etree.ElementTree as ET
from pathlib import Path
from typing import TypedDict

METRIC_FIELDS = ("waiting", "timeLoss", "duration", "arrived")
TRIPINFO_FIELDS = {
    "waiting": "waitingTime",
    "timeLoss": "timeLoss",
    "duration": "duration",
}

class TripMetrics(TypedDict):
    waiting: float | None
    timeLoss: float | None
    duration: float | None
    arrived: int


def summarize_tripinfo(tripinfo_file: Path) -> TripMetrics:
    root = ET.parse(tripinfo_file).getroot()
    trips = root.findall("tripinfo")
    if not trips:
        raise ValueError(f"No tripinfo records found in {tripinfo_file}")

    totals = {field: 0.0 for field in TRIPINFO_FIELDS}
    arrived = 0
    for trip in trips:
        trip_id = trip.get("id", "<unknown>")
        values: dict[str, float] = {}
        for metric, attribute in TRIPINFO_FIELDS.items():
            raw_value = trip.get(attribute)
            if raw_value is None:
                raise ValueError(
                    f"Trip {trip_id} in {tripinfo_file} is missing {attribute}"
                )
            value = float(raw_value)
            if not math.isfinite(value) or value < 0:
                raise ValueError(
                    f"Trip {trip_id} in {tripinfo_file} has invalid "
                    f"{attribute}: {raw_value}"
                )
            values[metric] = value

        raw_arrival = trip.get("arrival")
        if raw_arrival is None:
            raise ValueError(
                f"Trip {trip_id} in {tripinfo_file} is unfinished (missing arrival)"
            )
        arrival = float(raw_arrival)
        if not math.isfinite(arrival) or arrival < 0:
            raise ValueError(
                f"Trip {trip_id} in {tripinfo_file} has invalid arrival: "
                f"{raw_arrival}"
            )
        arrived += 1
        for metric, value in values.items():
            totals[metric] += value

    means = {
        metric: totals[metric] / arrived if arrived else None
        for metric in TRIPINFO_FIELDS
    }
    return {
        "waiting": means["waiting"],
        "timeLoss": means["timeLoss"],
        "duration": means["duration"],
        "arrived": arrived,
    }


def write_metrics_csv(
    tripinfo_file: Path,
    output_file: Path,
) -> TripMetrics:
    metrics = summarize_tripinfo(tripinfo_file)
    output_file.parent.mkdir(parents=True, exist_ok=True)
    with output_file.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(METRIC_FIELDS)
        writer.writerow([metrics[field] for field in METRIC_FIELDS])
    return metrics


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("tripinfo", type=Path, help="SUMO tripinfo XML file")
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("metrics.csv"),
        help="destination CSV (default: metrics.csv)",
    )
    args = parser.parse_args()
    write_metrics_csv(args.tripinfo, args.output)


if __name__ == "__main__":
    main()
