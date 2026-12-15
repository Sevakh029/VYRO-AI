"""SUMO executable and tool discovery shared by scenario and experiment runners."""

from __future__ import annotations

import os
import shutil
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path


@dataclass(frozen=True)
class SumoTools:
    binary: Path
    random_trips: Path


def resolve_sumo_tools(
    sumo_home: Path,
    *,
    os_name: str | None = None,
    which: Callable[[str], str | None] = shutil.which,
) -> SumoTools:
    platform = os_name or os.name
    binary_name = "sumo.exe" if platform == "nt" else "sumo"
    home_binary = sumo_home / "bin" / binary_name
    path_binary = which("sumo")
    binary = home_binary if home_binary.is_file() else Path(path_binary) if path_binary else None
    random_trips = sumo_home / "tools" / "randomTrips.py"
    missing = []
    if binary is None or not binary.is_file():
        missing.append(f"SUMO executable ({home_binary} or PATH)")
    if not random_trips.is_file():
        missing.append(f"randomTrips.py ({random_trips})")
    if missing:
        raise FileNotFoundError("Required SUMO tools not found: " + ", ".join(missing))
    return SumoTools(binary, random_trips)


def build_random_trips_command(
    *,
    python_executable: str,
    random_trips: Path,
    network_file: Path,
    route_file: Path,
    error_log: Path,
    seed: int,
    demand_period_seconds: float,
    demand_duration_seconds: int,
) -> list[str]:
    return [
        python_executable,
        str(random_trips),
        "--net-file",
        str(network_file),
        "--route-file",
        str(route_file),
        "--output-trip-file",
        str(route_file.with_suffix(".trips.xml")),
        "--begin",
        "0",
        "--end",
        str(demand_duration_seconds),
        "--period",
        str(demand_period_seconds),
        "--seed",
        str(seed),
        "--min-distance",
        "50",
        "--validate",
        "--error-log",
        str(error_log),
    ]
