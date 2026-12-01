"""Combine real fixed-time and VYRO trip metrics for dashboard comparison."""

from __future__ import annotations

import argparse
import csv
import math
from pathlib import Path

METRIC_FIELDS = ("waiting", "timeLoss", "duration", "arrived")
SEEDS = (100, 101, 102)


def _read_metrics(path: Path) -> dict[str, float | int]:
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != 1:
        raise ValueError(f"{path} must contain exactly one metrics row")
    metrics: dict[str, float | int] = {}
    for field in METRIC_FIELDS:
        raw = rows[0].get(field)
        if raw is None:
            raise ValueError(f"{path} is missing {field}")
        value = float(raw)
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"{path} has invalid {field}: {raw}")
        metrics[field] = int(value) if field == "arrived" else value
    if metrics["arrived"] == 0:
        raise ValueError(f"{path} has no completed trips")
    return metrics


def build_comparison_csv(results_root: Path, output_file: Path) -> int:
    rows: list[list[str | int | float]] = []
    for seed in SEEDS:
        run_dir = results_root / f"d04_webster_seed{seed}"
        for policy, filename in (
            ("fixed", "metrics.csv"),
            ("vyro", "vyro_metrics.csv"),
        ):
            metrics = _read_metrics(run_dir / filename)
            rows.append([
                policy,
                "normal",
                seed,
                metrics["waiting"],
                metrics["timeLoss"],
                metrics["duration"],
                metrics["arrived"],
            ])

    output_file.parent.mkdir(parents=True, exist_ok=True)
    fields = ("policy", "scenario", "seed", *METRIC_FIELDS)
    with output_file.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(fields)
        writer.writerows(rows)
    return len(rows)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--results-root",
        type=Path,
        default=Path("sim/output"),
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("dashboard/public/mvp-results.csv"),
    )
    args = parser.parse_args()
    count = build_comparison_csv(args.results_root, args.output)
    print(f"Wrote {count} policy/seed rows to {args.output}")


if __name__ == "__main__":
    main()
