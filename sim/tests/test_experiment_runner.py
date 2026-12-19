import json
from pathlib import Path
from typing import TypedDict, Unpack

import pytest

from sim.experiment_runner import run_experiment, run_experiment_matrix


class RunnerArguments(TypedDict):
    network_file: Path
    routes_file: Path
    signals_file: Path
    policy: str
    seed: int
    end_s: int
    additional_files: Path | None
    evidence_dir: Path


def test_experiment_run_records_reproducible_metadata(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[2]
    network = root / "sim" / "net" / "yerevan_v0.net.xml"
    routes = tmp_path / "normal.rou.xml"
    signals = root / "sim" / "signals.json"
    routes.write_text("<routes />\n", encoding="utf-8")

    def fake_runner(**kwargs: Unpack[RunnerArguments]) -> dict[str, float | int]:
        assert kwargs["policy"] == "fixed"
        assert kwargs["seed"] == 100
        return {
            "waiting": 12.5,
            "timeLoss": 18.2,
            "duration": 75.0,
            "arrived": 60,
        }

    record = run_experiment(
        root=root,
        network_file=network,
        routes_file=routes,
        signals_file=signals,
        policy="fixed",
        scenario="normal",
        seed=100,
        end_s=1800,
        output_dir=tmp_path / "results",
        runner=fake_runner,
    )
    run_dir = tmp_path / "results" / "normal_fixed_seed100"
    assert record["seed"] == 100
    assert record["policy"] == "fixed"
    assert record["scenario"] == "normal"
    assert record["end_s"] == 1800
    assert isinstance(record["git_worktree_clean"], bool)
    assert record["additional_files"] == "sim/plans/yerevan_v0_webster.add.xml"
    assert (run_dir / "metrics.csv").is_file()
    assert json.loads((run_dir / "run.json").read_text(encoding="utf-8")) == record


def test_experiment_uses_explicit_measured_fixed_time_plan(
    tmp_path: Path,
) -> None:
    root = Path(__file__).resolve().parents[2]
    routes = tmp_path / "normal.rou.xml"
    additional_files = tmp_path / "measured-webster.add.xml"
    routes.write_text("<routes />\n", encoding="utf-8")
    additional_files.write_text("<additional />\n", encoding="utf-8")
    observed: dict[str, object] = {}

    def fake_runner(**kwargs: Unpack[RunnerArguments]) -> dict[str, float | int]:
        observed.update(kwargs)
        return {
            "waiting": 1.0,
            "timeLoss": 2.0,
            "duration": 3.0,
            "arrived": 4,
        }

    record = run_experiment(
        root=root,
        network_file=root / "sim" / "net" / "yerevan_v0.net.xml",
        routes_file=routes,
        signals_file=root / "sim" / "signals.json",
        policy="fixed",
        scenario="normal",
        seed=100,
        end_s=1800,
        output_dir=tmp_path / "results",
        additional_files=additional_files,
        runner=fake_runner,
    )

    assert observed["additional_files"] == additional_files
    assert record["additional_files"] == additional_files.resolve().as_posix()
    rerun_command = record["rerun_command"]
    assert isinstance(rerun_command, str)
    assert "--additional-files" in rerun_command


def test_experiment_rejects_seed_outside_mvp_tuning_range(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[2]
    with pytest.raises(ValueError, match="TUNING_SEEDS"):
        run_experiment(
            root=root,
            network_file=root / "sim" / "net" / "yerevan_v0.net.xml",
            routes_file=tmp_path / "routes.rou.xml",
            signals_file=root / "sim" / "signals.json",
            policy="fixed",
            scenario="normal",
            seed=500,
            end_s=1800,
            output_dir=tmp_path,
        )


def test_experiment_matrix_pairs_same_seed_routes_across_policies(
    tmp_path: Path,
) -> None:
    root = Path(__file__).resolve().parents[2]
    route_dir = tmp_path / "{workspace}"
    route_dir.mkdir()
    routes_template = str(route_dir / "normal_seed{seed}.rou.xml")
    for seed in (100, 101):
        (route_dir / f"normal_seed{seed}.rou.xml").write_text(
            "<routes />\n",
            encoding="utf-8",
        )
    calls: list[tuple[str, int, Path]] = []

    def fake_runner(**kwargs: Unpack[RunnerArguments]) -> dict[str, float | int]:
        calls.append(
            (
                str(kwargs["policy"]),
                int(kwargs["seed"]),
                Path(kwargs["routes_file"]),
            )
        )
        return {
            "waiting": 1.0,
            "timeLoss": 2.0,
            "duration": 3.0,
            "arrived": 4,
        }

    records = run_experiment_matrix(
        root=root,
        network_file=root / "sim" / "net" / "yerevan_v0.net.xml",
        signals_file=root / "sim" / "signals.json",
        scenario="normal",
        seeds=[100, 101],
        routes_template=routes_template,
        end_s=1800,
        output_dir=tmp_path / "matrix",
        runner=fake_runner,
    )

    assert len(records) == 4
    for seed in (100, 101):
        paired = [call for call in calls if call[1] == seed]
        assert {call[0] for call in paired} == {"fixed", "vyro"}
        assert paired[0][2] == paired[1][2]


def test_experiment_runner_refuses_to_overwrite_existing_run(
    tmp_path: Path,
) -> None:
    root = Path(__file__).resolve().parents[2]
    run_dir = tmp_path / "results" / "normal_fixed_seed100"
    run_dir.mkdir(parents=True)
    evidence = run_dir / "preserved.txt"
    evidence.write_text("original evidence", encoding="utf-8")

    with pytest.raises(FileExistsError, match="Refusing to overwrite"):
        run_experiment(
            root=root,
            network_file=root / "sim" / "net" / "yerevan_v0.net.xml",
            routes_file=root / "sim" / "output" / "d04_seed100" / "normal_seed100.rou.xml",
            signals_file=root / "sim" / "signals.json",
            policy="fixed",
            scenario="normal",
            seed=100,
            end_s=1800,
            output_dir=tmp_path / "results",
            runner=lambda **_: {
                "waiting": 1.0,
                "timeLoss": 2.0,
                "duration": 3.0,
                "arrived": 4,
            },
        )

    assert evidence.read_text(encoding="utf-8") == "original evidence"


def test_repeated_fixed_seed_metrics_are_identical(tmp_path: Path) -> None:
    def fake_runner(**kwargs: Unpack[RunnerArguments]) -> dict[str, float | int]:
        assert kwargs["seed"] == 100
        return {
            "waiting": 12.5,
            "timeLoss": 18.2,
            "duration": 75.0,
            "arrived": 60,
        }

    root = Path(__file__).resolve().parents[2]
    routes = tmp_path / "routes.rou.xml"
    routes.write_text("<routes />\n", encoding="utf-8")
    for suffix in ("a", "b"):
        run_experiment(
            root=root,
            network_file=root / "sim" / "net" / "yerevan_v0.net.xml",
            routes_file=routes,
            signals_file=root / "sim" / "signals.json",
            policy="fixed",
            scenario="normal",
            seed=100,
            end_s=1800,
            output_dir=tmp_path / suffix,
            runner=fake_runner,
        )
    first = (tmp_path / "a" / "normal_fixed_seed100" / "metrics.csv").read_text()
    second = (tmp_path / "b" / "normal_fixed_seed100" / "metrics.csv").read_text()
    assert first == second
