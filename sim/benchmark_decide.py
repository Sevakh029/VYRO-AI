"""Measure decision latency for one configured state per signal."""

from __future__ import annotations

import argparse
import json
import math
import os
import platform
import statistics
import time
from datetime import UTC, datetime
from pathlib import Path

from vyro_controller.decide import decide
from vyro_controller.state import SystemState
from vyro_controller.sumo_config import adapt_sumo_signal_records
from vyro_controller.types import SignalConfig


def _load_benchmark_inputs(
    signals_file: Path,
) -> tuple[dict[str, SignalConfig], list[SystemState]]:
    document = json.loads(signals_file.read_text(encoding="utf-8"))
    if not isinstance(document, list):
        raise ValueError("signals file must contain an array")
    configs, _ = adapt_sumo_signal_records(document)
    timestamp = datetime.now(UTC)
    states: list[SystemState] = []
    for signal_id, config in configs.items():
        green = next(phase for phase in config.phases if phase.kind == "green")
        detector_ids = {
            detector_id for phase in config.phases for detector_id in phase.detector_ids
        }
        states.append(
            SystemState(
                intersection_id=signal_id,
                phase_id=green.phase,
                time_in_phase_s=0.0,
                detector_counts={detector_id: 1 for detector_id in detector_ids},
                timestamp=timestamp,
            )
        )
    if not states:
        raise ValueError("signals file contains no configured signals")
    return configs, states


def _decide_all(
    configs: dict[str, SignalConfig],
    states: list[SystemState],
) -> None:
    for state in states:
        decide(state, configs)


def benchmark_decide(
    *,
    signals_file: Path,
    iterations: int = 1000,
    warmup_iterations: int = 100,
    threshold_ms: float = 100.0,
) -> dict[str, object]:
    if iterations <= 0:
        raise ValueError("iterations must be positive")
    if warmup_iterations < 0:
        raise ValueError("warmup_iterations must be non-negative")
    if not math.isfinite(threshold_ms) or threshold_ms <= 0:
        raise ValueError("threshold_ms must be finite and positive")

    configs, states = _load_benchmark_inputs(signals_file)
    for _ in range(warmup_iterations):
        _decide_all(configs, states)

    samples_ms: list[float] = []
    for _ in range(iterations):
        started = time.perf_counter_ns()
        _decide_all(configs, states)
        samples_ms.append((time.perf_counter_ns() - started) / 1_000_000)

    ordered_samples = sorted(samples_ms)
    p95_index = max(0, math.ceil(0.95 * iterations) - 1)
    maximum_ms = ordered_samples[-1]
    return {
        "signals_file": str(signals_file.resolve()),
        "signal_count": len(states),
        "iterations": iterations,
        "warmup_iterations": warmup_iterations,
        "threshold_ms": threshold_ms,
        "p50_ms": statistics.median(ordered_samples),
        "p95_ms": ordered_samples[p95_index],
        "max_ms": maximum_ms,
        "passed": maximum_ms < threshold_ms,
        "machine": {
            "platform": platform.platform(),
            "processor": platform.processor(),
            "cpu_count": os.cpu_count(),
            "python": platform.python_version(),
        },
    }


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument(
        "--signals",
        type=Path,
        default=Path(__file__).resolve().with_name("signals.json"),
    )
    parser.add_argument("--iterations", type=int, default=1000)
    parser.add_argument("--warmup-iterations", type=int, default=100)
    parser.add_argument("--threshold-ms", type=float, default=100.0)
    args = parser.parse_args()

    report = benchmark_decide(
        signals_file=args.signals.resolve(),
        iterations=args.iterations,
        warmup_iterations=args.warmup_iterations,
        threshold_ms=args.threshold_ms,
    )
    print(json.dumps(report, indent=2))
    if not report["passed"]:
        raise SystemExit(1)


if __name__ == "__main__":
    main()
