"""Run the VYRO controller against SUMO libsumo without MQTT or TraCI."""

from __future__ import annotations

import argparse
import csv
import json
import tempfile
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypedDict

from vyro_controller.decide import decide
from vyro_controller.state import SystemState
from vyro_controller.types import parse_signals_config

try:
    from .tripinfo_to_metrics import summarize_tripinfo
except ImportError:
    from tripinfo_to_metrics import summarize_tripinfo


class HeadlessMetrics(TypedDict):
    waiting: float
    timeLoss: float
    duration: float
    arrived: int


def _load_module() -> Any:
    try:
        import libsumo as simulation

        return simulation
    except ImportError as exc:
        raise RuntimeError(
            "libsumo is required for the headless runner; install SUMO with "
            "Python bindings and set SUMO_HOME"
        ) from exc


def _controller_config(signals_file: Path) -> dict[str, Any]:
    document = json.loads(signals_file.read_text(encoding="utf-8"))
    signals: dict[str, Any] = {}
    for record in document:
        signal_id = record["signal_id"]
        phases: dict[str, dict[str, Any]] = {}
        kinds: dict[str, str] = {}
        for phase in record["phases"]:
            index = int(phase["index"])
            state = str(phase["state"]).lower()
            duration = float(phase["duration_s"])
            if "g" in state:
                kind = "green"
            elif "y" in state:
                kind = "yellow"
            else:
                kind = "all_red"
            kinds[str(index)] = kind
            phases[str(index)] = {
                "min_green_s": duration if kind == "green" else 0.0,
                "yellow_s": duration if kind == "yellow" else 0.0,
                "all_red_s": duration if kind == "all_red" else 0.0,
                "detector_ids": tuple(record.get("lanes", [])),
                "weight": 1.0,
            }
        green = [int(key) for key, kind in kinds.items() if kind == "green"]
        if len(green) != 1:
            raise ValueError(f"signal {signal_id} must have exactly one green phase")
        for index_text, kind in kinds.items():
            index = int(index_text)
            if kind == "green":
                phases[index_text]["allowed_next"] = [
                    int(next_index)
                    for next_index, next_kind in kinds.items()
                    if next_kind == "yellow"
                ] or [index]
            elif kind == "yellow":
                phases[index_text]["allowed_next"] = [
                    int(next_index)
                    for next_index, next_kind in kinds.items()
                    if next_kind == "all_red"
                ]
            else:
                phases[index_text]["allowed_next"] = green
        signals[signal_id] = {"phases": phases}
    return {"signals": signals}


def run_headless(
    *,
    network_file: Path,
    routes_file: Path,
    signals_file: Path,
    policy: str,
    seed: int,
    end_s: int = 300,
    additional_files: Path | None = None,
) -> HeadlessMetrics:
    if policy not in {"fixed", "vyro"}:
        raise ValueError("policy must be fixed or vyro")
    if not network_file.is_file():
        raise FileNotFoundError(network_file)
    if not routes_file.is_file():
        raise FileNotFoundError(routes_file)
    if additional_files is None:
        candidate = signals_file.resolve().parent / "plans" / "yerevan_v0_webster.add.xml"
        if candidate.is_file():
            additional_files = candidate
    if additional_files is not None and not additional_files.is_file():
        raise FileNotFoundError(additional_files)

    simulation = _load_module()
    with tempfile.TemporaryDirectory(prefix="vyro-libsumo-") as directory:
        tripinfo_file = Path(directory) / "tripinfo.xml"
        simulation_options = [
            "--net-file",
            str(network_file),
            "--route-files",
            str(routes_file),
            "--seed",
            str(seed),
            "--end",
            str(end_s),
            "--no-step-log",
            "true",
            "--duration-log.statistics",
            "--tripinfo-output",
            str(tripinfo_file),
        ]
        if additional_files is not None:
            simulation_options.extend([
                "--additional-files",
                str(additional_files),
            ])
        simulation.load(simulation_options)
        try:
            document = json.loads(signals_file.read_text(encoding="utf-8"))
            config = parse_signals_config(_controller_config(signals_file))
            for record in document:
                for lane in record.get("lanes", []):
                    if lane not in simulation.lane.getIDList():
                        raise ValueError(f"lane {lane} is not present in the SUMO network")

            for _step in range(end_s):
                if policy == "vyro":
                    for record in document:
                        signal_id = record["signal_id"]
                        if signal_id not in simulation.trafficlight.getIDList():
                            continue
                        current = int(simulation.trafficlight.getPhase(signal_id))
                        duration = float(
                            simulation.trafficlight.getPhaseDuration(signal_id)
                        )
                        next_switch = float(
                            simulation.trafficlight.getNextSwitch(signal_id)
                        )
                        elapsed_in_phase = (
                            duration
                            - max(
                                next_switch - simulation.simulation.getTime(),
                                0.0,
                            )
                            if next_switch > 0
                            else 0.0
                        )
                        counts = {
                            lane: int(
                                simulation.lane.getLastStepHaltingNumber(lane)
                            )
                            for lane in record.get("lanes", [])
                        }
                        state = SystemState(
                            intersection_id=signal_id,
                            phase_id=current,
                            time_in_phase_s=max(elapsed_in_phase, 0.0),
                            detector_counts=counts,
                            timestamp=datetime.now(UTC),
                        )
                        for action in decide(state, config):
                            if action.phase != current:
                                simulation.trafficlight.setPhase(signal_id, action.phase)
                simulation.simulationStep()
        finally:
            simulation.close()

        metrics = summarize_tripinfo(tripinfo_file)
    if metrics["arrived"] == 0:
        raise RuntimeError(f"SUMO produced no completed trips for seed {seed}")
    waiting = metrics["waiting"]
    time_loss = metrics["timeLoss"]
    duration = metrics["duration"]
    if waiting is None or time_loss is None or duration is None:
        raise RuntimeError(f"SUMO trip metrics are incomplete for seed {seed}")
    return {
        "waiting": waiting,
        "timeLoss": time_loss,
        "duration": duration,
        "arrived": metrics["arrived"],
    }


def write_metrics(
    output_file: Path,
    metrics: HeadlessMetrics,
) -> None:
    output_file.parent.mkdir(parents=True, exist_ok=True)
    fields = ("waiting", "timeLoss", "duration", "arrived")
    with output_file.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(fields)
        writer.writerow([metrics[field] for field in fields])


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--network", type=Path, required=True)
    parser.add_argument("--routes", type=Path, required=True)
    parser.add_argument("--signals", type=Path, default=Path("sim/signals.json"))
    parser.add_argument("--additional-files", type=Path)
    parser.add_argument("--policy", choices=("fixed", "vyro"), required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--end", type=int, default=300)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    metrics = run_headless(
        network_file=args.network,
        routes_file=args.routes,
        signals_file=args.signals,
        policy=args.policy,
        seed=args.seed,
        end_s=args.end,
        additional_files=args.additional_files,
    )
    write_metrics(args.output, metrics)


if __name__ == "__main__":
    main()
