from pathlib import Path

import pytest

from sim.run_tuning_matrix import SCENARIO_PERIODS, generate_routes


def test_tuning_scenarios_are_normal_and_approved_heavy_profile() -> None:
    assert SCENARIO_PERIODS == {"normal": 2.0, "heavy": 1.333}


def test_tuning_route_generation_requires_sumo_home(tmp_path: Path, monkeypatch) -> None:
    monkeypatch.delenv("SUMO_HOME", raising=False)
    with pytest.raises(RuntimeError, match="SUMO_HOME"):
        generate_routes(
            output_dir=tmp_path,
            network_file=tmp_path / "network.net.xml",
            seed=100,
            scenario="normal",
        )
