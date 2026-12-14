import json
from pathlib import Path


ROOT = Path(__file__).resolve().parents[2]


def test_mvp_demo_config_matches_tuning_selection() -> None:
    config = json.loads(
        (ROOT / "sim" / "demo_mvp.json").read_text(encoding="utf-8")
    )

    assert config["scenario"] == "normal"
    assert config["policy"] == "vyro"
    assert config["seed"] == 102
    assert config["duration_seconds"] == 600
    assert config["demand_period_seconds"] == 2.0
    assert config["network_file"] == "sim/net/yerevan_v0.net.xml"
    assert config["signals_file"] == "sim/signals.json"
    assert config["routes_file"] == "sim/output/mvp-normal-seed102.rou.xml"
