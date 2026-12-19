"""Generate the configured normal-demand MVP routes with the installed SUMO tools."""

from __future__ import annotations

import argparse
import json
import math
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

from vyro_controller.seeds import TUNING_SEEDS

try:
    from .route_checks import check_routes
    from .sumo_tools import build_random_trips_command, resolve_sumo_tools
except ImportError:
    from route_checks import check_routes
    from sumo_tools import build_random_trips_command, resolve_sumo_tools

ROOT = Path(__file__).resolve().parents[1]
DEMO_CONFIG = ROOT / "sim" / "demo_mvp.json"


def load_demo_config(config_path: Path = DEMO_CONFIG) -> dict[str, object]:
    config = json.loads(config_path.read_text(encoding="utf-8"))
    if not isinstance(config, dict):
        raise ValueError(f"Demo config must be a JSON object: {config_path}")
    if config.get("scenario") != "normal" or config.get("policy") != "vyro":
        raise ValueError("MVP demo config must use normal scenario and vyro policy")
    seed = config.get("seed")
    if isinstance(seed, bool) or not isinstance(seed, int) or seed not in TUNING_SEEDS:
        raise ValueError("MVP demo seed must be a reserved tuning seed (100-109)")
    for key in ("network_file", "routes_file"):
        if not isinstance(config.get(key), str) or not config[key]:
            raise ValueError(f"MVP demo config must specify {key}")
    duration = config.get("duration_seconds")
    if isinstance(duration, bool) or not isinstance(duration, int) or duration <= 0:
        raise ValueError("MVP demo duration_seconds must be a positive integer")
    period = config.get("demand_period_seconds")
    if (
        isinstance(period, bool)
        or not isinstance(period, (int, float))
        or not math.isfinite(period)
        or period <= 0
    ):
        raise ValueError("MVP demo demand_period_seconds must be positive")
    return config


def route_path_for_seed(
    config: dict[str, object],
    seed: int,
    *,
    root: Path = ROOT,
) -> Path:
    configured_seed = config["seed"]
    route_path = root / str(config["routes_file"])
    if seed == configured_seed:
        return route_path
    marker = f"seed{configured_seed}"
    if marker not in route_path.name:
        raise ValueError(
            f"Configured routes_file must include {marker} to select another seed"
        )
    return route_path.with_name(route_path.name.replace(marker, f"seed{seed}", 1))


def generate_demo_routes(
    *,
    config_path: Path = DEMO_CONFIG,
    seed: int | None = None,
    root: Path = ROOT,
    sumo_home: Path | None = None,
    python_executable: str = sys.executable,
    output_dir: Path | None = None,
) -> Path:
    config = load_demo_config(config_path)
    selected_seed = config["seed"] if seed is None else seed
    if (
        isinstance(selected_seed, bool)
        or not isinstance(selected_seed, int)
        or selected_seed not in TUNING_SEEDS
    ):
        raise ValueError("Demo routes require a reserved tuning seed (100-109)")

    network_file = root / str(config["network_file"])
    if not network_file.is_file():
        raise FileNotFoundError(f"SUMO network does not exist: {network_file}")
    selected_sumo_home = sumo_home or (
        Path(os.environ["SUMO_HOME"]) if os.environ.get("SUMO_HOME") else None
    )
    if selected_sumo_home is None:
        raise RuntimeError("SUMO_HOME is not set")

    tools = resolve_sumo_tools(selected_sumo_home)
    route_file = route_path_for_seed(config, selected_seed, root=root)
    if output_dir is not None:
        route_file = output_dir / route_file.name
        if route_file.exists():
            raise FileExistsError(f"Refusing to overwrite {route_file}")
    error_log = route_file.with_suffix(".routing.log")
    route_file.parent.mkdir(parents=True, exist_ok=True)
    command = build_random_trips_command(
        python_executable=python_executable,
        random_trips=tools.random_trips,
        network_file=network_file,
        route_file=route_file,
        error_log=error_log,
        seed=selected_seed,
        demand_period_seconds=float(config["demand_period_seconds"]),
        demand_duration_seconds=int(config["duration_seconds"]),
    )
    subprocess.run(command, cwd=root, check=True)
    if not route_file.is_file():
        raise RuntimeError(f"SUMO route generation did not create {route_file}")
    expected = math.ceil(int(config["duration_seconds"]) / float(config["demand_period_seconds"]))
    validate_demand(route_file, expected)
    check_routes(
        route_file, network_file, count=expected,
        period=float(config["demand_period_seconds"]), trips=route_file.with_suffix(".trips.xml"),
    )
    return route_file


def validate_demand(route_file: Path, expected: int) -> None:
    vehicles = ET.parse(route_file).getroot().findall("vehicle")
    ids = {vehicle.get("id") for vehicle in vehicles}
    if len(vehicles) != expected or len(ids) != expected or not all(ids):
        raise ValueError(f"Expected {expected} distinct demo vehicles in {route_file}")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--config", type=Path, default=DEMO_CONFIG)
    parser.add_argument("--seed", type=int)
    parser.add_argument("--output-dir", type=Path)
    args = parser.parse_args()
    print(generate_demo_routes(config_path=args.config, seed=args.seed, output_dir=args.output_dir))


if __name__ == "__main__":
    main()