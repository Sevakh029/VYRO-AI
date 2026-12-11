"""Compare same-seed headless and live KPI evidence for D07.02/D07.03."""

from __future__ import annotations

import argparse
import csv
import json
import math
from collections.abc import Iterable
from pathlib import Path

METRIC_FIELDS = ("waiting", "timeLoss", "duration", "arrived")


def read_metrics(path: Path) -> dict[tuple[str, str, int], dict[str, float]]:
    rows: dict[tuple[str, str, int], dict[str, float]] = {}
    with path.open("r", encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        for row in reader:
            key = (row["scenario"], row["policy"], int(row["seed"]))
            values: dict[str, float] = {}
            for field in METRIC_FIELDS:
                value = float(row[field])
                if not math.isfinite(value):
                    raise ValueError(f"{path}: {field} must be finite")
                values[field] = value
            rows[key] = values
    return rows


def compare_metrics(
    headless: dict[tuple[str, str, int], dict[str, float]],
    live: dict[tuple[str, str, int], dict[str, float]],
    *,
    tolerance: float,
) -> list[dict[str, object]]:
    if tolerance < 0:
        raise ValueError("tolerance must be non-negative")
    mismatches: list[dict[str, object]] = []
    for key in sorted(set(headless) & set(live)):
        scenario, policy, seed = key
        for field in METRIC_FIELDS:
            baseline = headless[key][field]
            observed = live[key][field]
            denominator = max(abs(baseline), 1.0)
            relative_difference = abs(observed - baseline) / denominator
            if relative_difference > tolerance:
                mismatches.append(
                    {
                        "scenario": scenario,
                        "policy": policy,
                        "seed": seed,
                        "metric": field,
                        "headless": baseline,
                        "live": observed,
                        "relative_difference": relative_difference,
                    }
                )
    missing = sorted((set(headless) | set(live)) - (set(headless) & set(live)))
    if missing:
        raise ValueError(f"headless/live keys do not match: {missing}")
    return mismatches


def write_report(
    output: Path,
    *,
    headless_path: Path,
    live_path: Path,
    tolerance: float,
    mismatches: Iterable[dict[str, object]],
) -> None:
    report = {
        "headless": str(headless_path),
        "live": str(live_path),
        "relative_tolerance": tolerance,
        "mismatches": list(mismatches),
        "pass": not any(True for _ in mismatches),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--headless", type=Path, required=True)
    parser.add_argument("--live", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--tolerance", type=float, default=0.10)
    args = parser.parse_args()
    if not math.isfinite(args.tolerance) or args.tolerance < 0:
        raise ValueError("tolerance must be finite and non-negative")
    headless = read_metrics(args.headless)
    live = read_metrics(args.live)
    mismatches = compare_metrics(headless, live, tolerance=args.tolerance)
    write_report(
        args.output,
        headless_path=args.headless,
        live_path=args.live,
        tolerance=args.tolerance,
        mismatches=mismatches,
    )
    print(json.dumps({"pass": not mismatches, "mismatches": mismatches}, indent=2))
    if mismatches:
        raise SystemExit(2)


if __name__ == "__main__":
    main()
