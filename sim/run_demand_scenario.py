"""Generate and run a reproducible 15-minute synthetic demand scenario."""

import argparse
import hashlib
import json
import os
import subprocess
import sys
import xml.etree.ElementTree as ET
from pathlib import Path

try:
    from .sumo_tools import build_random_trips_command, resolve_sumo_tools
except ImportError:
    from sumo_tools import build_random_trips_command, resolve_sumo_tools

DEMAND_DURATION_SECONDS = 900
DRAIN_TIMEOUT_SECONDS = 900
SCENARIOS = {
    "normal": 2.0,
    "heavy": 1.333,
}


def validate_completed_run(summary_file: Path, tripinfo_file: Path) -> tuple[int, float]:
    summary = ET.parse(summary_file).getroot()
    if not len(summary):
        raise RuntimeError("SUMO summary contains no simulation steps")
    final_step = summary[-1]
    loaded = int(final_step.attrib["loaded"])
    inserted = int(final_step.attrib["inserted"])
    running = int(final_step.attrib["running"])
    waiting = int(final_step.attrib["waiting"])
    ended = int(final_step.attrib["ended"])
    teleports = int(final_step.attrib["teleports"])
    collisions = int(final_step.attrib["collisions"])
    if inserted != loaded or running or waiting or ended != loaded:
        raise RuntimeError(
            "demand did not clear before the drain timeout: "
            f"loaded={loaded}, inserted={inserted}, running={running}, "
            f"waiting={waiting}, ended={ended}"
        )
    if teleports or collisions:
        raise RuntimeError(
            f"simulation had {teleports} teleports and {collisions} collisions"
        )

    tripinfos = ET.parse(tripinfo_file).getroot()
    if len(tripinfos) != loaded:
        raise RuntimeError("tripinfo output contains missing trips")
    arrival_values: list[float] = []
    for trip in tripinfos:
        arrival_text = trip.attrib.get("arrival")
        if arrival_text is None:
            raise RuntimeError("tripinfo output contains unfinished or missing trips")
        arrival = float(arrival_text)
        if arrival < 0:
            raise RuntimeError("tripinfo output contains unfinished trips with arrival=-1")
        arrival_values.append(arrival)
    last_arrival = max(arrival_values, default=0.0)
    return loaded, last_arrival


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--seed", type=int, required=True, help="reproducible demand seed")
    parser.add_argument(
        "--scenario",
        choices=tuple(SCENARIOS),
        default="normal",
    )
    parser.add_argument(
        "--output-dir",
        type=Path,
        default=Path(__file__).resolve().parent / "output",
    )
    parser.add_argument(
        "--additional-files",
        type=Path,
        help="optional SUMO additional file such as the Webster fixed-time plan",
    )
    args = parser.parse_args()

    sumo_home_value = os.getenv("SUMO_HOME")
    if not sumo_home_value:
        raise RuntimeError("SUMO_HOME is not set")
    sumo_home = Path(sumo_home_value)
    sumo_tools = resolve_sumo_tools(sumo_home)
    sumo_binary = sumo_tools.binary
    random_trips = sumo_tools.random_trips
    network_file = Path(__file__).resolve().parent / "net" / "yerevan_v0.net.xml"
    for required_file in (sumo_binary, random_trips, network_file):
        if not required_file.is_file():
            raise FileNotFoundError(f"Required SUMO input does not exist: {required_file}")
    if args.additional_files is not None and not args.additional_files.is_file():
        raise FileNotFoundError(
            f"SUMO additional file does not exist: {args.additional_files}"
        )

    output_dir = args.output_dir.resolve()
    output_dir.mkdir(parents=True, exist_ok=True)
    demand_period_seconds = SCENARIOS[args.scenario]
    prefix = f"{args.scenario}_seed{args.seed}"
    route_file = output_dir / f"{prefix}.rou.xml"
    error_log = output_dir / f"{prefix}.routing.log"
    summary_file = output_dir / f"{prefix}.summary.xml"
    tripinfo_file = output_dir / f"{prefix}.tripinfo.xml"
    completion_file = output_dir / f"{prefix}.completion.json"
    existing_outputs = (
        route_file,
        error_log,
        summary_file,
        tripinfo_file,
        completion_file,
    )
    existing = [str(path) for path in existing_outputs if path.exists()]
    if existing:
        raise FileExistsError(
            "Refusing to overwrite existing scenario evidence: "
            + ", ".join(existing)
        )

    random_trips_command = build_random_trips_command(
        python_executable=sys.executable,
        random_trips=random_trips,
        network_file=network_file,
        route_file=route_file,
        error_log=error_log,
        seed=args.seed,
        demand_period_seconds=demand_period_seconds,
        demand_duration_seconds=DEMAND_DURATION_SECONDS,
    )
    subprocess.run(
        random_trips_command,
        check=True,
        cwd=output_dir,
    )

    sumo_command = [
        str(sumo_binary),
        "--net-file",
        str(network_file),
        "--route-files",
        str(route_file),
        "--seed",
        str(args.seed),
        "--end",
        str(DEMAND_DURATION_SECONDS + DRAIN_TIMEOUT_SECONDS),
        "--time-to-teleport",
        "-1",
        "--summary-output",
        str(summary_file),
        "--tripinfo-output",
        str(tripinfo_file),
        "--tripinfo-output.write-unfinished",
        "--no-step-log",
        "true",
        "--duration-log.statistics",
    ]
    if args.additional_files is not None:
        sumo_command.extend(["--additional-files", str(args.additional_files.resolve())])
    subprocess.run(sumo_command, check=True)

    trip_count, final_time = validate_completed_run(summary_file, tripinfo_file)
    sumo_version = subprocess.run(
        [str(sumo_binary), "--version"],
        check=True,
        capture_output=True,
        text=True,
    )
    final_step = ET.parse(summary_file).getroot()[-1]
    tripinfo_hash = hashlib.sha256(tripinfo_file.read_bytes()).hexdigest()
    completion_file.write_text(
        json.dumps(
            {
                "scenario": args.scenario,
                "seed": args.seed,
                "sumo_version": (sumo_version.stdout or sumo_version.stderr).strip(),
                "random_trips_command": random_trips_command,
                "sumo_command": sumo_command,
                "network_sha256": hashlib.sha256(
                    network_file.read_bytes()
                ).hexdigest(),
                "route_sha256": hashlib.sha256(route_file.read_bytes()).hexdigest(),
                "random_trips_sha256": hashlib.sha256(
                    random_trips.read_bytes()
                ).hexdigest(),
                "runner_sha256": hashlib.sha256(
                    Path(__file__).read_bytes()
                ).hexdigest(),
                "demand_duration_seconds": DEMAND_DURATION_SECONDS,
                "simulation_horizon_seconds": DEMAND_DURATION_SECONDS
                + DRAIN_TIMEOUT_SECONDS,
                "loaded": int(final_step.attrib["loaded"]),
                "inserted": int(final_step.attrib["inserted"]),
                "running": int(final_step.attrib["running"]),
                "waiting": int(final_step.attrib["waiting"]),
                "ended": int(final_step.attrib["ended"]),
                "teleports": int(final_step.attrib["teleports"]),
                "collisions": int(final_step.attrib["collisions"]),
                "tripinfo_sha256": tripinfo_hash,
                "completed_trip_count": trip_count,
                "last_arrival_seconds": final_time,
            },
            indent=2,
        )
        + "\n",
        encoding="utf-8",
    )
    print(
        f"Completed {args.scenario} seed {args.seed}: {trip_count} trips, "
        f"{DEMAND_DURATION_SECONDS}s demand, drained by {final_time:g}s; "
        "0 teleports and 0 collisions."
    )


if __name__ == "__main__":
    main()
