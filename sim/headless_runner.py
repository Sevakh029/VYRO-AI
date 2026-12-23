"""Run the VYRO controller against SUMO libsumo without MQTT or TraCI."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import os
import tempfile
from collections.abc import Mapping
from datetime import UTC, datetime
from pathlib import Path
from typing import Any, TypedDict

from vyro_controller.decide import decide
from vyro_controller.estimator import estimate_queues
from vyro_controller.pressure import PhaseWaitTracker
from vyro_controller.state import SystemState
from vyro_controller.sumo_config import adapt_sumo_signal_records
from vyro_controller.timing_model import DecisionTreeQueueModel

try:
    from .phase_timing import elapsed_phase_seconds
    from .tripinfo_to_metrics import summarize_tripinfo
except ImportError:
    from phase_timing import elapsed_phase_seconds
    from tripinfo_to_metrics import summarize_tripinfo


class HeadlessMetrics(TypedDict):
    waiting: float
    timeLoss: float
    duration: float
    arrived: int


TIMING_TRAINING_HORIZON_S = 5


def load_timing_model(path: Path) -> DecisionTreeQueueModel:
    document = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict):
        raise ValueError("timing model file must contain a JSON object")
    return DecisionTreeQueueModel.from_dict(document)


def _sha256_file(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _validate_completion(summary_file: Path, tripinfo_file: Path) -> dict[str, int]:
    import xml.etree.ElementTree as ET

    summary = ET.parse(summary_file).getroot()
    if not len(summary):
        raise RuntimeError("SUMO summary contains no simulation steps")
    final_step = summary[-1]
    required = ("loaded", "inserted", "running", "waiting", "ended", "teleports", "collisions")
    missing = [key for key in required if key not in final_step.attrib]
    if missing:
        raise RuntimeError("SUMO summary is missing fields: " + ", ".join(missing))
    values = {key: int(final_step.attrib[key]) for key in required}
    if (
        values["loaded"] != values["inserted"]
        or values["running"]
        or values["waiting"]
        or values["ended"] != values["loaded"]
    ):
        raise RuntimeError(f"SUMO run ended with unfinished trips: {values}")
    if values["teleports"] or values["collisions"]:
        raise RuntimeError(f"SUMO run had teleports or collisions: {values}")
    tripinfos = ET.parse(tripinfo_file).getroot().findall("tripinfo")
    if len(tripinfos) != values["loaded"]:
        raise RuntimeError(
            "tripinfo count does not match loaded trips: "
            f"{len(tripinfos)} != {values['loaded']}"
        )
    return values


def _load_module() -> Any:
    try:
        import libsumo as simulation

        return simulation
    except ImportError:
        try:
            import traci as simulation

            return simulation
        except ImportError as exc:
            raise RuntimeError(
                "libsumo or traci is required for the headless runner; "
                "install SUMO with Python bindings and set SUMO_HOME"
            ) from exc


def run_headless(
    *,
    network_file: Path,
    routes_file: Path,
    signals_file: Path,
    policy: str,
    seed: int,
    end_s: int = 300,
    additional_files: Path | None = None,
    evidence_dir: Path | None = None,
    queue_evaluation_file: Path | None = None,
    queue_training_file: Path | None = None,
    timing_model: DecisionTreeQueueModel | None = None,
) -> HeadlessMetrics:
    if policy not in {"fixed", "vyro", "vyro_ai"}:
        raise ValueError("policy must be fixed, vyro, or vyro_ai")
    if policy == "vyro_ai" and timing_model is None:
        raise ValueError("vyro_ai policy requires a trained timing model")
    if policy != "vyro_ai" and timing_model is not None:
        raise ValueError("timing_model requires the vyro_ai policy")
    if queue_evaluation_file is not None and policy == "fixed":
        raise ValueError("queue evaluation requires an adaptive policy")
    if queue_training_file is not None and policy != "fixed":
        raise ValueError("queue training data must be collected with the fixed policy")
    if queue_evaluation_file is not None and queue_evaluation_file.exists():
        raise FileExistsError(f"Refusing to overwrite queue evaluation: {queue_evaluation_file}")
    if queue_training_file is not None and queue_training_file.exists():
        raise FileExistsError(f"Refusing to overwrite queue training data: {queue_training_file}")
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
    temporary_directory = (
        tempfile.TemporaryDirectory(prefix="vyro-libsumo-")
        if evidence_dir is None
        else None
    )
    directory = (
        Path(temporary_directory.name)
        if temporary_directory is not None
        else evidence_dir
    )
    assert directory is not None
    directory.mkdir(parents=True, exist_ok=True)
    tripinfo_file = directory / "tripinfo.xml"
    summary_file = directory / "summary.xml"
    completion_file = directory / "completion.json"
    if evidence_dir is not None and any(
        path.exists() for path in (tripinfo_file, summary_file, completion_file)
    ):
        raise FileExistsError(f"Refusing to overwrite simulation evidence in {directory}")
    is_traci = simulation.__name__.startswith("traci")
    sumo_binary: Path | None = None
    if is_traci:
        sumo_home_value = os.getenv("SUMO_HOME")
        if not sumo_home_value:
            raise RuntimeError("SUMO_HOME is required for the TraCI fallback")
        sumo_binary = (
            Path(sumo_home_value)
            / "bin"
            / ("sumo.exe" if os.name == "nt" else "sumo")
        )
        if not sumo_binary.is_file():
            raise RuntimeError(f"SUMO executable not found: {sumo_binary}")
        version = None
    else:
        version = simulation.getVersion()
    try:
        queue_rows: list[tuple[float, str, str, int, int, int]] = []
        training_rows: list[tuple[int, str, int, int, float, int]] = []
        pending_training: dict[str, list[tuple[int, int, int, float]]] = {}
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
            "--tripinfo-output.write-unfinished",
            "true",
            "--summary-output",
            str(summary_file),
        ]
        if additional_files is not None:
            simulation_options.extend([
                "--additional-files",
                str(additional_files),
            ])
        if is_traci:
            if sumo_binary is None:
                raise RuntimeError("SUMO executable was not resolved for the TraCI fallback")
            simulation.start([str(sumo_binary), *simulation_options])
            version = simulation.getVersion()
        else:
            simulation.load(simulation_options)
        try:
            document = json.loads(signals_file.read_text(encoding="utf-8"))
            config = adapt_sumo_signal_records(document)[0]
            phase_wait_tracker = PhaseWaitTracker(max_elapsed_s=1.0)
            queue_approaches: dict[str, list[tuple[str, str]]] = {}
            for record in document:
                signal_id = record["signal_id"]
                detector_ids = {
                    detector_id
                    for phase in config[signal_id].phases
                    for detector_id in phase.detector_ids
                }
                for lane in detector_ids:
                    if lane not in simulation.lane.getIDList():
                        raise ValueError(f"lane {lane} is not present in the SUMO network")
                if queue_evaluation_file is not None:
                    approach_ids = record.get("approaches")
                    lanes = record.get("lanes")
                    if (
                        not isinstance(approach_ids, list)
                        or not isinstance(lanes, list)
                        or not approach_ids
                        or len(approach_ids) != len(lanes)
                        or any(
                            not isinstance(value, str) or not value
                            for value in (*approach_ids, *lanes)
                        )
                    ):
                        raise ValueError(
                            f"signal {signal_id} must define equally sized "
                            "approaches and lanes for queue evaluation"
                        )
                    if any(lane not in detector_ids for lane in lanes):
                        raise ValueError(
                            f"signal {signal_id} approach lane is not a configured detector"
                        )
                    queue_approaches[signal_id] = list(zip(approach_ids, lanes, strict=True))

            if queue_evaluation_file is not None:
                available_signals = set(simulation.trafficlight.getIDList())
                missing_signals = set(queue_approaches) - available_signals
                if missing_signals:
                    raise ValueError(
                        f"configured signals missing from SUMO: {sorted(missing_signals)}"
                    )

            if queue_training_file is not None:
                pending_training = {record["signal_id"]: [] for record in document}

            for step_index in range(1, end_s + 1):
                simulation.simulationStep()
                if policy in {"vyro", "vyro_ai"} or queue_training_file is not None:
                    time_s = float(simulation.simulation.getTime())
                    for record in document:
                        signal_id = record["signal_id"]
                        if signal_id not in simulation.trafficlight.getIDList():
                            continue
                        current = int(simulation.trafficlight.getPhase(signal_id))
                        elapsed_in_phase = elapsed_phase_seconds(
                            simulation,
                            signal_id,
                        )
                        detector_ids = {
                            detector_id
                            for phase in config[signal_id].phases
                            for detector_id in phase.detector_ids
                        }
                        counts = {
                            lane: int(
                                simulation.lane.getLastStepHaltingNumber(lane)
                            )
                            for lane in detector_ids
                        }
                        if queue_training_file is not None:
                            phase_config = next(
                                phase
                                for phase in config[signal_id].phases
                                if phase.phase == current
                            )
                            queue_count = sum(
                                counts.get(lane, 0)
                                for lane in phase_config.detector_ids
                            )
                            pending = pending_training[signal_id]
                            remaining_pending: list[tuple[int, int, int, float]] = []
                            for (
                                sample_step,
                                sample_phase,
                                sample_queue,
                                sample_elapsed,
                            ) in pending:
                                target_step = (
                                    sample_step + TIMING_TRAINING_HORIZON_S
                                )
                                if target_step == step_index:
                                    if (
                                        phase_config.kind == "green"
                                        and current == sample_phase
                                    ):
                                        training_rows.append(
                                            (
                                                seed,
                                                signal_id,
                                                sample_phase,
                                                sample_queue,
                                                sample_elapsed,
                                                queue_count,
                                            )
                                        )
                                elif target_step > step_index:
                                    remaining_pending.append(
                                        (
                                            sample_step,
                                            sample_phase,
                                            sample_queue,
                                            sample_elapsed,
                                        )
                                    )
                            pending_training[signal_id] = remaining_pending
                            if phase_config.kind == "green":
                                pending_training[signal_id].append(
                                    (
                                        step_index,
                                        current,
                                        queue_count,
                                        max(elapsed_in_phase, 0.0),
                                    )
                                )
                                if phase_config.max_green_s is None:
                                    raise ValueError(
                                        f"signal {signal_id} has no maximum-green "
                                        "bound for timing-model training"
                                    )
                                simulation.trafficlight.setPhaseDuration(
                                    signal_id,
                                    max(
                                        phase_config.max_green_s - elapsed_in_phase,
                                        0.001,
                                    ),
                                )
                        if policy not in {"vyro", "vyro_ai"}:
                            continue
                        state = SystemState(
                            intersection_id=signal_id,
                            phase_id=current,
                            time_in_phase_s=max(elapsed_in_phase, 0.0),
                            detector_counts=counts,
                            timestamp=datetime.fromtimestamp(
                                time_s,
                                UTC,
                            ),
                        )
                        state = phase_wait_tracker.update(state, config[signal_id])
                        estimates = (
                            estimate_queues(state) if queue_evaluation_file is not None else {}
                        )
                        for action in decide(
                            state,
                            config,
                            timing_model=(
                                timing_model if policy == "vyro_ai" else None
                            ),
                        ):
                            if action.phase != current:
                                simulation.trafficlight.setPhase(signal_id, action.phase)
                            simulation.trafficlight.setPhaseDuration(
                                signal_id, action.hold_s
                            )
                        if queue_evaluation_file is not None:
                            for approach_id, lane_id in queue_approaches[signal_id]:
                                estimated = estimates.get(lane_id, 0)
                                actual = sum(
                                    simulation.vehicle.getSpeed(vehicle_id) <= 0.1
                                    for vehicle_id in simulation.lane.getLastStepVehicleIDs(lane_id)
                                )
                                queue_rows.append(
                                    (
                                        time_s,
                                        signal_id,
                                        approach_id,
                                        estimated,
                                        actual,
                                        abs(estimated - actual),
                                    )
                                )
        finally:
            simulation.close()

        metrics = summarize_tripinfo(tripinfo_file)
        completion = _validate_completion(summary_file, tripinfo_file)
        if evidence_dir is not None:
            completion_file.write_text(
                json.dumps(
                    {
                        "libsumo_version": version,
                        "summary": completion,
                        "tripinfo_sha256": _sha256_file(tripinfo_file),
                        "summary_sha256": _sha256_file(summary_file),
                    },
                    indent=2,
                )
                + "\n",
                encoding="utf-8",
            )
    finally:
        if temporary_directory is not None:
            temporary_directory.cleanup()
    if metrics["arrived"] == 0:
        raise RuntimeError(f"SUMO produced no completed trips for seed {seed}")
    waiting = metrics["waiting"]
    time_loss = metrics["timeLoss"]
    duration = metrics["duration"]
    if waiting is None or time_loss is None or duration is None:
        raise RuntimeError(f"SUMO trip metrics are incomplete for seed {seed}")
    if metrics["arrived"] != completion["loaded"]:
        raise RuntimeError(
            "SUMO arrived-trip count does not match loaded trips: "
            f"{metrics['arrived']} != {completion['loaded']}"
        )
    if queue_evaluation_file is not None:
        queue_evaluation_file.parent.mkdir(parents=True, exist_ok=True)
        with queue_evaluation_file.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(
                (
                    "time_s",
                    "signal_id",
                    "approach_id",
                    "estimated_queue",
                    "actual_queue",
                    "absolute_error",
                )
            )
            writer.writerows(queue_rows)
    if queue_training_file is not None:
        if not training_rows:
            raise RuntimeError(
                f"SUMO produced no timing-model training rows for seed {seed}"
            )
        queue_training_file.parent.mkdir(parents=True, exist_ok=True)
        with queue_training_file.open("x", encoding="utf-8", newline="") as stream:
            writer = csv.writer(stream)
            writer.writerow(
                (
                    "seed",
                    "signal_id",
                    "phase",
                    "queue_count",
                    "elapsed_green_s",
                    "future_queue_count",
                )
            )
            writer.writerows(training_rows)
    return {
        "waiting": waiting,
        "timeLoss": time_loss,
        "duration": duration,
        "arrived": metrics["arrived"],
    }


def write_metrics(
    output_file: Path,
    metrics: Mapping[str, object],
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
    parser.add_argument("--policy", choices=("fixed", "vyro", "vyro_ai"), required=True)
    parser.add_argument("--seed", type=int, required=True)
    parser.add_argument("--end", type=int, default=300)
    parser.add_argument("--output", type=Path, required=True)
    parser.add_argument("--timing-model", type=Path)
    args = parser.parse_args()
    timing_model = (
        load_timing_model(args.timing_model) if args.timing_model is not None else None
    )
    metrics = run_headless(
        network_file=args.network,
        routes_file=args.routes,
        signals_file=args.signals,
        policy=args.policy,
        seed=args.seed,
        end_s=args.end,
        additional_files=args.additional_files,
        timing_model=timing_model,
    )
    write_metrics(args.output, metrics)


if __name__ == "__main__":
    main()
