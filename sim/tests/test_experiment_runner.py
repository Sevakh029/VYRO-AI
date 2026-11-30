import json
from pathlib import Path

from sim.experiment_runner import run_experiment


def test_experiment_run_records_reproducible_metadata(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[2]
    network = root / "sim" / "net" / "yerevan_v0.net.xml"
    routes = tmp_path / "normal.rou.xml"
    signals = root / "sim" / "signals.json"
    routes.write_text("<routes />\n", encoding="utf-8")

    def fake_runner(**kwargs: object) -> dict[str, float | int]:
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


def test_experiment_rejects_tuning_seeds(tmp_path: Path) -> None:
    root = Path(__file__).resolve().parents[2]
    try:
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
    except ValueError as exc:
        assert "TUNING_SEEDS" in str(exc)
    else:
        raise AssertionError("tuning seed was accepted for a test experiment")


def test_repeated_fixed_seed_metrics_are_identical(tmp_path: Path) -> None:
    def fake_runner(**kwargs: object) -> dict[str, float | int]:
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
