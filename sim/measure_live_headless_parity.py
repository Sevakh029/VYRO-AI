"""Compare matching live-bridge and headless SUMO run metrics."""

from __future__ import annotations

import argparse
import csv
import json
import math
from pathlib import Path

try:
    from .tripinfo_to_metrics import summarize_tripinfo
except ImportError:
    from tripinfo_to_metrics import summarize_tripinfo

COMPARABLE_FIELDS = ("waiting", "timeLoss", "duration", "arrived")


def read_metrics(path: Path) -> dict[str, float | int]:
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != 1:
        raise ValueError(f"{path} must contain exactly one metrics row")
    result: dict[str, float | int] = {}
    for field in COMPARABLE_FIELDS:
        raw = rows[0].get(field)
        if raw is None:
            raise ValueError(f"{path} is missing {field}")
        value = float(raw)
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"{path} has invalid {field}: {raw}")
        if field == "arrived" and not value.is_integer():
            raise ValueError(f"{path} has fractional arrived count")
        result[field] = int(value) if field == "arrived" else value
    return result


def compare_metrics(
    headless_metrics_file: Path,
    live_tripinfo_file: Path,
    *,
    absolute_tolerance: float = 1e-9,
) -> dict[str, object]:
    if not math.isfinite(absolute_tolerance) or absolute_tolerance < 0:
        raise ValueError("absolute_tolerance must be non-negative")
    headless = read_metrics(headless_metrics_file)
    live = summarize_tripinfo(live_tripinfo_file)
    differences: dict[str, float] = {}
    for field in COMPARABLE_FIELDS:
        left = float(headless[field])
        right = float(live[field])
        differences[field] = abs(left - right)
        if differences[field] > absolute_tolerance:
            raise ValueError(
                f"headless/live parity mismatch for {field}: "
                f"headless={left:g}, live={right:g}, "
                f"difference={differences[field]:g}"
            )
    return {
        "headless": headless,
        "live": dict(live),
        "absolute_tolerance": absolute_tolerance,
        "differences": differences,
        "pass": True,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--headless-metrics", type=Path, required=True)
    parser.add_argument("--live-tripinfo", type=Path, required=True)
    parser.add_argument("--output", type=Path)
    parser.add_argument("--tolerance", type=float, default=1e-9)
    args = parser.parse_args()
    result = compare_metrics(
        args.headless_metrics.resolve(),
        args.live_tripinfo.resolve(),
        absolute_tolerance=args.tolerance,
    )
    if args.output is not None:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        args.output.write_text(json.dumps(result, indent=2) + "\n", encoding="utf-8")
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
