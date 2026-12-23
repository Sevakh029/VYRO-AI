from pathlib import Path

import pytest
from vyro_controller.timing_model import DecisionTreeQueueModel

from sim.headless_runner import run_headless
from sim.train_timing_model import train_and_evaluate


def _constant_model() -> DecisionTreeQueueModel:
    return DecisionTreeQueueModel.from_dict(
        {
            "format_version": 1,
            "features": ["queue_count", "elapsed_green_s"],
            "target": "future_queue_count",
            "horizon_s": 5,
            "tree": {
                "children_left": [-1],
                "children_right": [-1],
                "feature": [-2],
                "threshold": [-2],
                "value": [1],
            },
        }
    )


def test_training_rejects_reserved_seeds_before_starting_sumo(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="outside the tuning and held-out sets"):
        train_and_evaluate(
            root=tmp_path,
            output_dir=tmp_path / "outputs",
            train_seeds=[1000],
            evaluation_seeds=[100],
            end_s=1800,
            max_depth=5,
            min_samples_leaf=20,
        )


def test_evaluation_accepts_only_tuning_seeds(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="TUNING_SEEDS only"):
        train_and_evaluate(
            root=tmp_path,
            output_dir=tmp_path / "outputs",
            train_seeds=[200],
            evaluation_seeds=[201],
            end_s=1800,
            max_depth=5,
            min_samples_leaf=20,
        )


def test_headless_ai_policy_requires_a_loaded_model(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="requires a trained timing model"):
        run_headless(
            network_file=tmp_path / "network.net.xml",
            routes_file=tmp_path / "routes.rou.xml",
            signals_file=tmp_path / "signals.json",
            policy="vyro_ai",
            seed=100,
        )


def test_headless_rejects_unused_model_for_non_ai_policy(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="requires the vyro_ai policy"):
        run_headless(
            network_file=tmp_path / "network.net.xml",
            routes_file=tmp_path / "routes.rou.xml",
            signals_file=tmp_path / "signals.json",
            policy="fixed",
            seed=100,
            timing_model=_constant_model(),
        )
