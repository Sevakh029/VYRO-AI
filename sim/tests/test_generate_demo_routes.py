import json
import subprocess
from pathlib import Path

import pytest

from sim.generate_demo_routes import generate_demo_routes, validate_demand
from sim.sumo_tools import SumoTools

REPOSITORY_ROOT = Path(__file__).resolve().parents[2]


def test_generates_canonical_seed_102_routes_from_a_clean_output_dir(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = json.loads((REPOSITORY_ROOT / "sim" / "demo_mvp.json").read_text())
    network = tmp_path / config["network_file"]
    network.parent.mkdir(parents=True)
    network.write_text('<net><edge id="a"><lane index="0"/></edge></net>')
    config_path = tmp_path / "demo_mvp.json"
    config_path.write_text(json.dumps(config))
    sumo_home = tmp_path / "sumo"
    (sumo_home / "tools").mkdir(parents=True)
    (sumo_home / "bin").mkdir()
    random_trips = sumo_home / "tools" / "randomTrips.py"
    random_trips.write_text("")
    (sumo_home / "bin" / "sumo").write_text("")
    commands: list[list[str]] = []

    def fake_run(command: list[str], *, cwd: Path, check: bool) -> None:
        assert cwd == tmp_path
        assert check is True
        commands.append(command)
        route_path = Path(command[command.index("--route-file") + 1])
        route_path.write_text(
            "<routes>" + "".join(
                f'<vehicle id="{i}" depart="{2*i}"><route edges="a"/></vehicle>'
                for i in range(300)
            ) + "</routes>"
        )
        route_path.with_suffix(".trips.xml").write_text(
            "<routes>" + "".join(
                f'<trip id="{i}" depart="{2*i}" from="a" to="a"/>' for i in range(300)
            ) + "</routes>"
        )

    monkeypatch.setattr(
        "sim.generate_demo_routes.resolve_sumo_tools",
        lambda _: SumoTools(binary=sumo_home / "bin" / "sumo", random_trips=random_trips),
    )
    monkeypatch.setattr("sim.generate_demo_routes.subprocess.run", fake_run)

    route_path = generate_demo_routes(
        config_path=config_path,
        root=tmp_path,
        sumo_home=sumo_home,
    )

    assert route_path == tmp_path / config["routes_file"]
    assert route_path.is_file()
    assert commands[0][commands[0].index("--seed") + 1] == "102"
    assert commands[0][commands[0].index("--end") + 1] == "600"
    assert "--validate" in commands[0]


def test_rejects_held_out_demo_seed_before_running_sumo(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = json.loads((REPOSITORY_ROOT / "sim" / "demo_mvp.json").read_text())
    config_path = tmp_path / "demo_mvp.json"
    config_path.write_text(json.dumps(config))
    ran = False

    def fake_run(*args: object, **kwargs: object) -> None:
        nonlocal ran
        ran = True

    monkeypatch.setattr("sim.generate_demo_routes.subprocess.run", fake_run)

    with pytest.raises(ValueError, match="reserved tuning seed"):
        generate_demo_routes(
            config_path=config_path,
            seed=1000,
            root=tmp_path,
            sumo_home=tmp_path,
        )

    assert not ran


def test_route_generation_failure_is_not_hidden(
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    config = json.loads((REPOSITORY_ROOT / "sim" / "demo_mvp.json").read_text())
    network = tmp_path / config["network_file"]
    network.parent.mkdir(parents=True)
    network.write_text('<net><edge id="a"><lane index="0"/></edge></net>')
    config_path = tmp_path / "demo_mvp.json"
    config_path.write_text(json.dumps(config))
    sumo_home = tmp_path / "sumo"
    (sumo_home / "tools").mkdir(parents=True)
    (sumo_home / "bin").mkdir()
    random_trips = sumo_home / "tools" / "randomTrips.py"
    random_trips.write_text("")
    monkeypatch.setattr(
        "sim.generate_demo_routes.resolve_sumo_tools",
        lambda _: SumoTools(binary=sumo_home / "bin" / "sumo", random_trips=random_trips),
    )
    def fail_run(*args: object, **kwargs: object) -> None:
        raise subprocess.CalledProcessError(1, ["randomTrips.py"])

    monkeypatch.setattr("sim.generate_demo_routes.subprocess.run", fail_run)

    with pytest.raises(subprocess.CalledProcessError):
        generate_demo_routes(
            config_path=config_path,
            root=tmp_path,
            sumo_home=sumo_home,
        )

@pytest.mark.parametrize("ids", [[], [1], [1, 1]])
def test_detects_incomplete_or_duplicate_demo_demand(tmp_path, ids):
    route = tmp_path / "demo.rou.xml"
    route.write_text("<routes>" + "".join(f'<vehicle id="{i}"/>' for i in ids) + "</routes>")
    with pytest.raises(ValueError, match="distinct demo vehicles"):
        validate_demand(route, 2)
