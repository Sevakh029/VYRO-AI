"""Train and evaluate an offline queue-forecast model for green timing."""

from __future__ import annotations

import argparse
import csv
import json
import math
import os
import subprocess
import sys
from pathlib import Path
from statistics import mean
from typing import Literal

from vyro_controller.seeds import HELD_OUT_SEEDS, TUNING_SEEDS
from vyro_controller.timing_model import DecisionTreeQueueModel

try:
    from .headless_runner import (
        TIMING_TRAINING_HORIZON_S,
        run_headless,
    )
    from .sumo_tools import build_random_trips_command, resolve_sumo_tools
except ImportError:
    from headless_runner import (
        TIMING_TRAINING_HORIZON_S,
        run_headless,
    )
    from sumo_tools import build_random_trips_command, resolve_sumo_tools


TRAINING_FIELDS = (
    "seed",
    "signal_id",
    "phase",
    "queue_count",
    "elapsed_green_s",
    "future_queue_count",
)
EVALUATION_FIELDS = (
    "policy",
    "seed",
    "waiting",
    "timeLoss",
    "duration",
    "arrived",
)
TRAINING_DEMAND_PERIOD_SECONDS = 2.0
TRAINING_DEMAND_DURATION_SECONDS = 900
EvaluationField = Literal[
    "policy",
    "seed",
    "waiting",
    "timeLoss",
    "duration",
    "arrived",
]
EvaluationRow = dict[EvaluationField, str | int | float]

def _generate_routes(
    *,
    route_file: Path,
    network_file: Path,
    seed: int,
    random_trips: Path,
) -> None:
    if route_file.exists():
        raise FileExistsError(f"Refusing to overwrite generated routes: {route_file}")
    route_file.parent.mkdir(parents=True, exist_ok=True)
    error_log = route_file.with_suffix(".routing.log")
    command = build_random_trips_command(
        python_executable=sys.executable,
        random_trips=random_trips,
        network_file=network_file,
        route_file=route_file,
        error_log=error_log,
        seed=seed,
        demand_period_seconds=TRAINING_DEMAND_PERIOD_SECONDS,
        demand_duration_seconds=TRAINING_DEMAND_DURATION_SECONDS,
    )
    subprocess.run(command, check=True)
    if not route_file.is_file() or route_file.stat().st_size == 0:
        raise RuntimeError(f"SUMO route generation did not create {route_file}")


def _read_training_rows(paths: list[Path]) -> list[dict[str, str]]:
    rows: list[dict[str, str]] = []
    for path in paths:
        with path.open("r", encoding="utf-8", newline="") as stream:
            reader = csv.DictReader(stream)
            if tuple(reader.fieldnames or ()) != TRAINING_FIELDS:
                raise ValueError(f"unexpected training-data columns in {path}")
            rows.extend(reader)
    if not rows:
        raise ValueError("SUMO produced no timing-model training rows")
    return rows


def _fit_model(
    rows: list[dict[str, str]],
    *,
    max_depth: int,
    min_samples_leaf: int,
) -> tuple[dict[str, object], float]:
    try:
        from sklearn.metrics import mean_absolute_error
        from sklearn.tree import DecisionTreeRegressor
    except ImportError as exc:
        raise RuntimeError(
            "scikit-learn is required to train the timing model; "
            "install the repository requirements.txt"
        ) from exc

    features: list[list[float]] = []
    targets: list[float] = []
    for row in rows:
        queue_count = float(row["queue_count"])
        elapsed_green_s = float(row["elapsed_green_s"])
        future_queue_count = float(row["future_queue_count"])
        if any(
            not math.isfinite(value) or value < 0
            for value in (queue_count, elapsed_green_s, future_queue_count)
        ):
            raise ValueError("training data contains invalid queue or timing values")
        features.append([queue_count, elapsed_green_s])
        targets.append(future_queue_count)

    regressor = DecisionTreeRegressor(
        max_depth=max_depth,
        min_samples_leaf=min_samples_leaf,
        random_state=0,
    )
    regressor.fit(features, targets)
    tree = regressor.tree_
    model_document: dict[str, object] = {
        "format_version": 1,
        "features": ["queue_count", "elapsed_green_s"],
        "target": "future_queue_count",
        "horizon_s": TIMING_TRAINING_HORIZON_S,
        "training_rows": len(rows),
        "tree": {
            "children_left": tree.children_left.tolist(),
            "children_right": tree.children_right.tolist(),
            "feature": tree.feature.tolist(),
            "threshold": tree.threshold.tolist(),
            "value": tree.value[:, 0, 0].tolist(),
        },
    }
    DecisionTreeQueueModel.from_dict(model_document)
    train_mae = float(mean_absolute_error(targets, regressor.predict(features)))
    return model_document, train_mae


def _write_evaluation(
    output_file: Path,
    rows: list[EvaluationRow],
) -> dict[str, dict[str, float]]:
    with output_file.open("x", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=EVALUATION_FIELDS)
        writer.writeheader()
        writer.writerows(rows)

    summaries: dict[str, dict[str, float]] = {}
    for policy in ("fixed", "vyro", "vyro_ai"):
        policy_rows = [row for row in rows if row["policy"] == policy]
        if not policy_rows:
            raise ValueError(f"evaluation is missing policy {policy}")
        summaries[policy] = {
            metric: mean(float(row[metric]) for row in policy_rows)
            for metric in ("waiting", "timeLoss", "duration", "arrived")
        }
    return summaries


def train_and_evaluate(
    *,
    root: Path,
    output_dir: Path,
    train_seeds: list[int],
    evaluation_seeds: list[int],
    end_s: int,
    max_depth: int,
    min_samples_leaf: int,
) -> dict[str, object]:
    if not train_seeds or len(set(train_seeds)) != len(train_seeds):
        raise ValueError("training seeds must be a non-empty unique list")
    if not evaluation_seeds or len(set(evaluation_seeds)) != len(evaluation_seeds):
        raise ValueError("evaluation seeds must be a non-empty unique list")
    if set(train_seeds) & set(evaluation_seeds):
        raise ValueError("training and evaluation seeds must be disjoint")
    if any(seed < 0 for seed in (*train_seeds, *evaluation_seeds)):
        raise ValueError("seeds must be non-negative")
    if any(seed in TUNING_SEEDS or seed in HELD_OUT_SEEDS for seed in train_seeds):
        raise ValueError("training must use seeds outside the tuning and held-out sets")
    if any(seed not in TUNING_SEEDS for seed in evaluation_seeds):
        raise ValueError("evaluation may use TUNING_SEEDS only")
    if end_s <= TRAINING_DEMAND_DURATION_SECONDS:
        raise ValueError("end_s must allow the generated 900-second demand to clear")
    if max_depth <= 0 or min_samples_leaf <= 0:
        raise ValueError("tree depth and minimum leaf size must be positive")

    sumo_home_value = os.getenv("SUMO_HOME")
    if not sumo_home_value:
        raise RuntimeError("SUMO_HOME must point to the installed SUMO directory")
    tools = resolve_sumo_tools(Path(sumo_home_value))
    network_file = root / "sim" / "net" / "yerevan_v0.net.xml"
    signals_file = root / "sim" / "signals.json"
    if not network_file.is_file():
        raise FileNotFoundError(network_file)
    if not signals_file.is_file():
        raise FileNotFoundError(signals_file)

    output_dir.mkdir(parents=True, exist_ok=True)
    training_paths: list[Path] = []
    route_paths: dict[int, Path] = {}
    all_seeds = [*train_seeds, *evaluation_seeds]
    reserved_outputs = [
        output_dir / "timing_model.json",
        output_dir / "evaluation.csv",
        output_dir / "evaluation.json",
        *(output_dir / f"training_seed{seed}.csv" for seed in train_seeds),
        *(
            generated_file
            for seed in all_seeds
            for generated_file in (
                output_dir / "routes" / f"normal_seed{seed}.rou.xml",
                output_dir / "routes" / f"normal_seed{seed}.rou.trips.xml",
                output_dir / "routes" / f"normal_seed{seed}.rou.routing.log",
            )
        ),
    ]
    existing_outputs = [path for path in reserved_outputs if path.exists()]
    if existing_outputs:
        raise FileExistsError(
            "Refusing to overwrite timing-model outputs: "
            + ", ".join(str(path) for path in existing_outputs)
        )
    for seed in all_seeds:
        route_file = output_dir / "routes" / f"normal_seed{seed}.rou.xml"
        _generate_routes(
            route_file=route_file,
            network_file=network_file,
            seed=seed,
            random_trips=tools.random_trips,
        )
        route_paths[seed] = route_file

    for seed in train_seeds:
        training_file = output_dir / f"training_seed{seed}.csv"
        run_headless(
            network_file=network_file,
            routes_file=route_paths[seed],
            signals_file=signals_file,
            policy="fixed",
            seed=seed,
            end_s=end_s,
            queue_training_file=training_file,
        )
        training_paths.append(training_file)

    training_rows = _read_training_rows(training_paths)
    model_document, training_mae = _fit_model(
        training_rows,
        max_depth=max_depth,
        min_samples_leaf=min_samples_leaf,
    )
    timing_model = DecisionTreeQueueModel.from_dict(model_document)

    evaluation_rows: list[EvaluationRow] = []
    for seed in evaluation_seeds:
        for policy in ("fixed", "vyro", "vyro_ai"):
            metrics = run_headless(
                network_file=network_file,
                routes_file=route_paths[seed],
                signals_file=signals_file,
                policy=policy,
                seed=seed,
                end_s=end_s,
                timing_model=timing_model if policy == "vyro_ai" else None,
            )
            evaluation_rows.append(
                {
                    "policy": policy,
                    "seed": seed,
                    "waiting": metrics["waiting"],
                    "timeLoss": metrics["timeLoss"],
                    "duration": metrics["duration"],
                    "arrived": metrics["arrived"],
                }
            )

    summary = _write_evaluation(output_dir / "evaluation.csv", evaluation_rows)
    ai_delta_vs_pressure = {
        metric: summary["vyro_ai"][metric] - summary["vyro"][metric]
        for metric in ("waiting", "timeLoss", "duration", "arrived")
    }
    model_path = output_dir / "timing_model.json"
    with model_path.open("x", encoding="utf-8") as stream:
        json.dump(model_document, stream, indent=2)
        stream.write("\n")
    report: dict[str, object] = {
        "training_seeds": train_seeds,
        "evaluation_seeds": evaluation_seeds,
        "training_rows": len(training_rows),
        "training_mae": training_mae,
        "model_file": str(model_path.resolve()),
        "mean_metrics_by_policy": summary,
        "ai_delta_vs_pressure": ai_delta_vs_pressure,
        "note": (
            "Evaluation uses TUNING_SEEDS only. HELD_OUT_SEEDS remain reserved "
            "for the final post-MVP experiment."
        ),
    }
    report_path = output_dir / "evaluation.json"
    with report_path.open("x", encoding="utf-8") as stream:
        json.dump(report, stream, indent=2)
        stream.write("\n")
    return report


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--train-seeds", type=int, nargs="+", default=[200, 201, 202, 203, 204])
    parser.add_argument(
        "--evaluation-seeds",
        type=int,
        nargs="+",
        default=list(TUNING_SEEDS),
    )
    parser.add_argument("--end", type=int, default=1800)
    parser.add_argument("--max-depth", type=int, default=5)
    parser.add_argument("--min-samples-leaf", type=int, default=20)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("results") / "ai-timing",
    )
    args = parser.parse_args()

    report = train_and_evaluate(
        root=Path(__file__).resolve().parents[1],
        output_dir=args.output.resolve(),
        train_seeds=args.train_seeds,
        evaluation_seeds=args.evaluation_seeds,
        end_s=args.end,
        max_depth=args.max_depth,
        min_samples_leaf=args.min_samples_leaf,
    )
    print(json.dumps(report, indent=2))


if __name__ == "__main__":
    main()
