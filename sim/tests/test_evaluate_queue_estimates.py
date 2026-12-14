import csv
import json
from pathlib import Path
from xml.etree import ElementTree

import pytest

from sim import evaluate_queue_estimates, headless_runner


class FakeSimulation:
    __name__ = "libsumo"

    def __init__(self) -> None:
        self.step = 0
        self.tripinfo_file: Path | None = None
        self.summary_file: Path | None = None
        self.lane = type(
            "Lane",
            (),
            {
                "getIDList": lambda _self: ["north_0"],
                "getLastStepHaltingNumber": lambda _self, _lane: 2,
                "getLastStepVehicleIDs": lambda _self, _lane: ["vehicle-1"],
            },
        )()
        self.vehicle = type(
            "Vehicle",
            (),
            {"getSpeed": lambda _self, _vehicle: 0.0},
        )()
        self.trafficlight = type(
            "TrafficLight",
            (),
            {
                "getIDList": lambda _self: ["signal-1"],
                "getPhase": lambda _self, _signal: 0,
                "getSpentDuration": lambda _self, _signal: 1.0,
                "setPhase": lambda _self, _signal, _phase: None,
                "setPhaseDuration": lambda _self, _signal, _duration: None,
            },
        )()
        self.simulation = type(
            "Simulation",
            (),
            {"getTime": lambda _self: float(self.step)},
        )()

    def getVersion(self) -> str:
        return "test"

    def load(self, options: list[str]) -> None:
        self.tripinfo_file = Path(options[options.index("--tripinfo-output") + 1])
        self.summary_file = Path(options[options.index("--summary-output") + 1])

    def simulationStep(self) -> None:
        self.step += 1

    def close(self) -> None:
        assert self.tripinfo_file is not None
        assert self.summary_file is not None
        ElementTree.ElementTree(
            ElementTree.fromstring(
                '<tripinfos><tripinfo id="vehicle-1" waitingTime="0" '
                'timeLoss="0" duration="1" arrival="1" /></tripinfos>'
            )
        ).write(self.tripinfo_file)
        ElementTree.ElementTree(
            ElementTree.fromstring(
                '<summary><step time="1" loaded="1" inserted="1" running="0" '
                'waiting="0" ended="1" teleports="0" collisions="0" /></summary>'
            )
        ).write(self.summary_file)


def _inputs(tmp_path: Path) -> tuple[Path, Path, Path]:
    network = tmp_path / "network.net.xml"
    routes = tmp_path / "routes.rou.xml"
    signals = tmp_path / "signals.json"
    network.write_text("<net />", encoding="utf-8")
    routes.write_text("<routes />", encoding="utf-8")
    signals.write_text(
        json.dumps(
            [
                {
                    "signal_id": "signal-1",
                    "phases": [
                        {
                            "index": 0,
                            "state": "G",
                            "duration_s": 30,
                            "detectors": ["north_0"],
                        },
                        {"index": 1, "state": "y", "duration_s": 4},
                        {"index": 2, "state": "r", "duration_s": 2},
                    ],
                    "valid_phase_indices": [0],
                    "approaches": ["north"],
                    "lanes": ["north_0"],
                }
            ]
        ),
        encoding="utf-8",
    )
    return network, routes, signals


def test_evaluator_records_estimate_against_independent_vehicle_count(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    network, routes, signals = _inputs(tmp_path)
    output = tmp_path / "queue-evaluation.csv"
    simulation = FakeSimulation()
    monkeypatch.setattr(headless_runner, "_load_module", lambda: simulation)

    result = evaluate_queue_estimates.run_queue_evaluation(
        network_file=network,
        routes_file=routes,
        signals_file=signals,
        seed=100,
        end_s=1,
        output_file=output,
    )

    with output.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert rows == [
        {
            "time_s": "1.0",
            "signal_id": "signal-1",
            "approach_id": "north",
            "estimated_queue": "2",
            "actual_queue": "1",
            "absolute_error": "1",
        }
    ]
    assert result["approaches"]["signal-1:north"]["mean_absolute_error"] == 1


def test_evaluator_rejects_non_tuning_seed_before_starting_sumo(
    tmp_path: Path,
) -> None:
    network, routes, signals = _inputs(tmp_path)

    with pytest.raises(ValueError, match="TUNING_SEEDS"):
        evaluate_queue_estimates.run_queue_evaluation(
            network_file=network,
            routes_file=routes,
            signals_file=signals,
            seed=1000,
            end_s=1,
            output_file=tmp_path / "queue-evaluation.csv",
        )
