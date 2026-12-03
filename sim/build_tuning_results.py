"""Aggregate real fixed/VYRO experiment metrics for tuning analysis."""

from __future__ import annotations

import argparse
import csv
import json
import math
import statistics
from pathlib import Path

from vyro_controller.seeds import TUNING_SEEDS

METRIC_FIELDS = ("waiting", "timeLoss", "duration", "arrived")
SCENARIOS = ("normal", "heavy")


def read_metrics(path: Path) -> dict[str, float | int]:
    with path.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    if len(rows) != 1:
        raise ValueError(f"{path} must contain exactly one metrics row")
    result: dict[str, float | int] = {}
    for field in METRIC_FIELDS:
        raw = (rows[0].get(field) if rows[0] else None)
        if raw is None:
            raise ValueError(f"{path} is missing {field}")
        value = float(raw)
        if not math.isfinite(value) or value < 0:
            raise ValueError(f"{path} has invalid {field}: {raw}")
        result[field] = int(value) if field == "arrived" else value
    if int(result["arrived"]) == 0:
        raise ValueError(f"{path} has no completed trips")
    return result


def mean_std(values: list[float]) -> tuple[float, float]:
    if not values:
        raise ValueError("cannot aggregate an empty metric list")
    mean = statistics.fmean(values)
    std = statistics.stdev(values) if len(values) > 1 else 0.0
    return mean, std


def build_tuning_results(
    *,
    results_root: Path,
    output_dir: Path,
    seeds: tuple[int, ...],
    scenarios: tuple[str, ...] = SCENARIOS,
) -> dict[str, object]:
    if not seeds or len(set(seeds)) != len(seeds):
        raise ValueError("seeds must be non-empty and unique")
    if any(seed not in TUNING_SEEDS for seed in seeds):
        raise ValueError("D07 tuning runs may use TUNING_SEEDS only")
    if not scenarios or any(scenario not in SCENARIOS for scenario in scenarios):
        raise ValueError("scenarios must be normal and/or heavy")

    rows: list[list[str | int | float]] = []
    summary: dict[str, object] = {"seeds": list(seeds), "scenarios": {}}
    for scenario in scenarios:
        scenario_summary: dict[str, object] = {}
        for seed in seeds:
            for policy in ("fixed", "vyro"):
                run_dir = results_root / f"{scenario}_{policy}_seed{seed}"
                metrics_file = run_dir / "metrics.csv"
                if not metrics_file.is_file():
                    raise FileNotFoundError(
                        f"Missing source metrics CSV: {metrics_file}"
                    )
                run_metadata = run_dir / "run.json"
                if not run_metadata.is_file():
                    raise FileNotFoundError(
                        f"Missing run metadata: {run_metadata}"
                    )
                metadata = json.loads(run_metadata.read_text(encoding="utf-8"))
                if (
                    metadata.get("scenario") != scenario
                    or metadata.get("policy") != policy
                    or metadata.get("seed") != seed
                ):
                    raise ValueError(f"Run metadata mismatch in {run_dir}")
                metrics = read_metrics(metrics_file)
                rows.append([
                    policy,
                    scenario,
                    seed,
                    metrics["waiting"],
                    metrics["timeLoss"],
                    metrics["duration"],
                    metrics["arrived"],
                ])
        for policy in ("fixed", "vyro"):
            policy_metrics = [row for row in rows if row[0] == policy and row[1] == scenario]
            scenario_summary[policy] = {
                field: mean_std([float(row[index]) for row in policy_metrics])
                for field, index in (
                    ("waiting", 3),
                    ("timeLoss", 4),
                    ("duration", 5),
                )
            }
        summary["scenarios"][scenario] = scenario_summary

    output_dir.mkdir(parents=True, exist_ok=True)
    csv_file = output_dir / "comparison.csv"
    fields = ("policy", "scenario", "seed", *METRIC_FIELDS)
    with csv_file.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(fields)
        writer.writerows(rows)

    aggregate_file = output_dir / "aggregate.json"
    aggregate_file.write_text(
        json.dumps(summary, indent=2) + "\n",
        encoding="utf-8",
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--results",
        type=Path,
        required=True,
        help="root containing scenario_policy_seedNNN run directories",
    )
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("results") / "tuning",
    )
    parser.add_argument(
        "--seeds",
        type=int,
        nargs="+",
        default=list(range(100, 105)),
    )
    parser.add_argument(
        "--scenarios",
        choices=("normal", "heavy"),
        nargs="+",
        default=["normal"],
    )
    args = parser.parse_args()
    summary = build_tuning_results(
        results_root=args.results.resolve(),
        output_dir=args.output.resolve(),
        seeds=tuple(args.seeds),
        scenarios=tuple(args.scenarios),
    )
    print(json.dumps(summary, indent=2))


if __name__ == "__main__":
    main()
