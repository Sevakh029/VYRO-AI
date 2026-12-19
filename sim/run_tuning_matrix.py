"""Generate and execute the D07.01 headless tuning matrix."""

from __future__ import annotations

import argparse
import csv
import json
import os
import subprocess
import sys
from pathlib import Path
from statistics import pstdev

from vyro_controller.seeds import TUNING_SEEDS

try:
    from .experiment_runner import run_experiment
    from .sumo_tools import build_random_trips_command, resolve_sumo_tools
except ImportError:
    from experiment_runner import run_experiment
    from sumo_tools import build_random_trips_command, resolve_sumo_tools

SCENARIO_PERIODS = {"normal": 2.0, "heavy": 1.333}
DEMAND_DURATION_SECONDS = 900


def write_tuning_summary(output_dir: Path) -> None:
    rows: list[dict[str, object]] = []
    for run_dir in sorted(output_dir.glob("*_*_seed*")):
        metrics_file = run_dir / "metrics.csv"
        run_file = run_dir / "run.json"
        if not metrics_file.is_file() or not run_file.is_file():
            continue
        record = json.loads(run_file.read_text(encoding="utf-8"))
        with metrics_file.open("r", encoding="utf-8", newline="") as stream:
            metrics = next(csv.DictReader(stream))
        rows.append(
            {
                "scenario": record["scenario"],
                "policy": record["policy"],
                "seed": record["seed"],
                **{
                    field: float(metrics[field])
                    for field in ("waiting", "timeLoss", "duration", "arrived")
                },
            }
        )

    matrix_file = output_dir / "matrix.csv"
    fields = ("scenario", "policy", "seed", "waiting", "timeLoss", "duration", "arrived")
    with matrix_file.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)

    grouped: dict[tuple[str, str], list[dict[str, object]]] = {}
    for row in rows:
        grouped.setdefault((str(row["scenario"]), str(row["policy"])), []).append(row)
    aggregate_file = output_dir / "aggregate.csv"
    aggregate_fields = (
        "scenario",
        "policy",
        "waiting_mean",
        "waiting_std",
        "timeLoss_mean",
        "timeLoss_std",
    )
    with aggregate_file.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=aggregate_fields)
        writer.writeheader()
        for (scenario, policy), group in sorted(grouped.items()):
            waiting = [float(row["waiting"]) for row in group]
            time_loss = [float(row["timeLoss"]) for row in group]
            writer.writerow(
                {
                    "scenario": scenario,
                    "policy": policy,
                    "waiting_mean": sum(waiting) / len(waiting),
                    "waiting_std": pstdev(waiting),
                    "timeLoss_mean": sum(time_loss) / len(time_loss),
                    "timeLoss_std": pstdev(time_loss),
                }
            )

    losses: list[str] = []
    for scenario in sorted({str(row["scenario"]) for row in rows}):
        for seed in sorted({int(row["seed"]) for row in rows if row["scenario"] == scenario}):
            fixed = next(
                (
                    row
                    for row in rows
                    if row["scenario"] == scenario
                    and row["seed"] == seed
                    and row["policy"] == "fixed"
                ),
                None,
            )
            vyro = next(
                (
                    row
                    for row in rows
                    if row["scenario"] == scenario
                    and row["seed"] == seed
                    and row["policy"] == "vyro"
                ),
                None,
            )
            if fixed is None or vyro is None:
                continue
            if float(vyro["waiting"]) > float(fixed["waiting"]):
                losses.append(
                    f"- {scenario} seed {seed}: VYRO waiting +"
                    f"{float(vyro['waiting']) - float(fixed['waiting']):.3f}s "
                    f"(fixed {fixed['waiting']:.3f}, VYRO {vyro['waiting']:.3f})"
                )
            if float(vyro["timeLoss"]) > float(fixed["timeLoss"]):
                losses.append(
                    f"- {scenario} seed {seed}: VYRO timeLoss +"
                    f"{float(vyro['timeLoss']) - float(fixed['timeLoss']):.3f}s "
                    f"(fixed {fixed['timeLoss']:.3f}, VYRO {vyro['timeLoss']:.3f})"
                )
    (output_dir / "losses.md").write_text(
        "# D07.01 VYRO losses versus fixed time\n\n"
        + ("\n".join(losses) if losses else "- No seed losses recorded.\n"),
        encoding="utf-8",
    )


def generate_routes(
    *,
    output_dir: Path,
    network_file: Path,
    seed: int,
    scenario: str,
) -> tuple[Path, Path]:
    sumo_home_value = os.getenv("SUMO_HOME")
    if not sumo_home_value:
        raise RuntimeError("SUMO_HOME is not set")
    tools = resolve_sumo_tools(Path(sumo_home_value))
    output_dir.mkdir(parents=True, exist_ok=True)
    route_file = output_dir / f"{scenario}_seed{seed}.rou.xml"
    error_log = output_dir / f"{scenario}_seed{seed}.routing.log"
    if route_file.exists():
        return route_file, error_log
    command = build_random_trips_command(
        python_executable=sys.executable,
        random_trips=tools.random_trips,
        network_file=network_file,
        route_file=route_file,
        error_log=error_log,
        seed=seed,
        demand_period_seconds=SCENARIO_PERIODS[scenario],
        demand_duration_seconds=DEMAND_DURATION_SECONDS,
    )
    subprocess.run(command, check=True)
    if not route_file.is_file():
        raise RuntimeError(f"route generation did not create {route_file}")
    return route_file, error_log


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seeds", type=int, nargs="+", default=[100, 101, 102, 103, 104])
    parser.add_argument(
        "--scenarios",
        nargs="+",
        choices=tuple(SCENARIO_PERIODS),
        default=["normal"],
    )
    parser.add_argument("--end", type=int, default=1800)
    parser.add_argument(
        "--output",
        type=Path,
        default=Path("results") / "tuning",
    )
    args = parser.parse_args()

    if any(seed not in TUNING_SEEDS for seed in args.seeds):
        parser.error("Only tuning seeds are permitted, including for route generation")
    if len(set(args.seeds)) != len(args.seeds) or len(set(args.scenarios)) != len(args.scenarios):
        parser.error("Duplicate matrix entries")
    root = Path(__file__).resolve().parents[1]
    network_file = root / "sim" / "net" / "yerevan_v0.net.xml"
    signals_file = root / "sim" / "signals.json"
    output_dir = args.output.resolve()
    routes_dir = output_dir / "routes"
    records: list[dict[str, object]] = []
    for scenario in args.scenarios:
        for seed in args.seeds:
            route_file, _ = generate_routes(
                output_dir=routes_dir,
                network_file=network_file,
                seed=seed,
                scenario=scenario,
            )
            for policy in ("fixed", "vyro"):
                records.append(
                    run_experiment(
                        root=root,
                        network_file=network_file,
                        routes_file=route_file,
                        signals_file=signals_file,
                        policy=policy,
                        scenario=scenario,
                        seed=seed,
                        end_s=args.end,
                        output_dir=output_dir,
                    )
                )
    write_tuning_summary(output_dir)
    print(json.dumps(records, indent=2))


if __name__ == "__main__":
    main()
