from pathlib import Path

import pytest

from sim.sumo_tools import build_random_trips_command, resolve_sumo_tools


@pytest.mark.parametrize(
    ("platform", "binary_name"),
    [("nt", "sumo.exe"), ("posix", "sumo")],
)
def test_sumo_tools_discovery_uses_platform_binary(
    tmp_path: Path,
    platform: str,
    binary_name: str,
) -> None:
    sumo_home = tmp_path / "sumo"
    binary = sumo_home / "bin" / binary_name
    random_trips = sumo_home / "tools" / "randomTrips.py"
    binary.parent.mkdir(parents=True)
    random_trips.parent.mkdir(parents=True)
    binary.touch()
    random_trips.touch()

    tools = resolve_sumo_tools(
        sumo_home,
        os_name=platform,
        which=lambda _: None,
    )

    assert tools.binary == binary
    assert tools.random_trips == random_trips


def test_linux_sumo_binary_can_be_discovered_on_path(tmp_path: Path) -> None:
    sumo_home = tmp_path / "sumo"
    random_trips = sumo_home / "tools" / "randomTrips.py"
    random_trips.parent.mkdir(parents=True)
    random_trips.touch()
    path_binary = tmp_path / "bin" / "sumo"
    path_binary.parent.mkdir()
    path_binary.touch()

    tools = resolve_sumo_tools(
        sumo_home,
        os_name="posix",
        which=lambda name: str(path_binary) if name == "sumo" else None,
    )

    assert tools.binary == path_binary


def test_random_trips_command_omits_incompatible_threads_option(tmp_path: Path) -> None:
    command = build_random_trips_command(
        python_executable="python",
        random_trips=tmp_path / "randomTrips.py",
        network_file=tmp_path / "network.net.xml",
        route_file=tmp_path / "routes.rou.xml",
        error_log=tmp_path / "routing.log",
        seed=100,
        demand_period_seconds=2.0,
        demand_duration_seconds=900,
    )

    assert "--threads" not in command
    assert command[command.index("--seed") + 1] == "100"
    assert command[command.index("--period") + 1] == "2.0"
    assert command[command.index("--output-trip-file") + 1] == str(
        (tmp_path / "routes.rou.xml").with_suffix(".trips.xml")
    )
    assert "--validate" in command
