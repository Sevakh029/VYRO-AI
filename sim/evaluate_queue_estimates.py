"""Compare VYRO queue estimates with SUMO vehicle ground truth."""

from __future__ import annotations

import argparse
import csv
import json
import statistics
from collections import defaultdict
from pathlib import Path
from typing import TypedDict

from vyro_controller.seeds import TUNING_SEEDS

try:
    from .headless_runner import run_headless
except ImportError:
    from headless_runner import run_headless


class ApproachSummary(TypedDict):
    samples: int
    estimated_mean: float
    actual_mean: float
    mean_absolute_error: float


def _summarize_queue_evaluation(output_file: Path) -> dict[str, ApproachSummary]:
    grouped: dict[tuple[str, str], list[tuple[int, int, int]]] = defaultdict(list)
    with output_file.open(encoding="utf-8", newline="") as stream:
        reader = csv.DictReader(stream)
        required_fields = {
            "signal_id",
            "approach_id",
            "estimated_queue",
            "actual_queue",
            "absolute_error",
        }
        if reader.fieldnames is None or not required_fields.issubset(reader.fieldnames):
            raise ValueError(f"{output_file} is missing queue evaluation columns")
        for row in reader:
            signal_id = row["signal_id"]
            approach_id = row["approach_id"]
            if not signal_id or not approach_id:
                raise ValueError(f"{output_file} contains a row without an approach ID")
            try:
                estimated = int(row["estimated_queue"])
                actual = int(row["actual_queue"])
                absolute_error = int(row["absolute_error"])
            except (TypeError, ValueError) as exc:
                raise ValueError(f"{output_file} contains invalid queue counts") from exc
            if min(estimated, actual, absolute_error) < 0 or absolute_error != abs(
                estimated - actual
            ):
                raise ValueError(f"{output_file} contains inconsistent queue counts")
            grouped[(signal_id, approach_id)].append((estimated, actual, absolute_error))
    if not grouped:
        raise ValueError(f"{output_file} contains no queue evaluation samples")
    return {
        f"{signal_id}:{approach_id}": {
            "samples": len(samples),
            "estimated_mean": statistics.fmean(row[0] for row in samples),
            "actual_mean": statistics.fmean(row[1] for row in samples),
            "mean_absolute_error": statistics.fmean(row[2] for row in samples),
        }
        for (signal_id, approach_id), samples in sorted(grouped.items())
    }


def run_queue_evaluation(
    *,
    network_file: Path,
    routes_file: Path,
    signals_file: Path,
    seed: int,
    end_s: int,
    output_file: Path,
    additional_files: Path | None = None,
) -> dict[str, object]:
    if seed not in TUNING_SEEDS:
        raise ValueError("queue evaluation may use TUNING_SEEDS only")
    if end_s <= 0:
        raise ValueError("end_s must be positive")
    metrics = run_headless(
        network_file=network_file,
        routes_file=routes_file,
        signals_file=signals_file,
        policy="vyro",
        seed=seed,
        end_s=end_s,
        additional_files=additional_files,
        queue_evaluation_file=output_file,
    )
    return {
        "output": str(output_file),
        "seed": seed,
        "policy": "vyro",
        "metrics": metrics,
        "approaches": _summarize_queue_evaluation(output_file),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--network", type=Path, required=True)
    parser.add_argument("--routes", type=Path, required=True)
    parser.add_argument("--signals", type=Path, default=Path("sim/signals.json"))
    parser.add_argument("--additional-files", type=Path)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--end", type=int, default=1800)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    result = run_queue_evaluation(
        network_file=args.network,
        routes_file=args.routes,
        signals_file=args.signals,
        seed=args.seed,
        end_s=args.end,
        output_file=args.output,
        additional_files=args.additional_files,
    )
    print(json.dumps(result, indent=2))


if __name__ == "__main__":
    main()
