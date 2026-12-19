"""Read-only pilot inputs. Write a paired, normal-demand diagnostic in a new directory."""

import argparse
import csv
import hashlib
import json
import subprocess
import xml.etree.ElementTree as ET
from collections import Counter
from pathlib import Path
from statistics import mean

from vyro_controller.seeds import TUNING_SEEDS

from sim.experiment_runner import EXPERIMENT_SOURCES
from sim.generate_fixed_time_plan import write_fixed_time_additional
from sim.headless_runner import run_headless
from sim.propose_junction import NETWORK, build
from sim.route_checks import check_routes
from sim.tripinfo_to_metrics import summarize_tripinfo

SIGNALS = Path("sim/signals.json")
OSM = Path("sim/osm/yerevan/barekamutyun_kievyan_bbox.osm.xml")
PLAN = Path("sim/plans/yerevan_v0_webster.add.xml")


def digest(file):
    return hashlib.sha256(file.read_bytes()).hexdigest()


def routes(seed):
    return Path(f"results/mvp/routes/normal_seed{seed}.rou.xml")


def topology(network=NETWORK, signals=SIGNALS, osm=OSM, plan=PLAN):
    net = ET.parse(network)
    nodes = {n.get("id"): n for n in ET.parse(osm).iter("node")}
    configs = json.loads(signals.read_bytes())
    programs = list(ET.parse(plan).iter("tlLogic"))
    ids = {s["signal_id"] for s in configs}
    if (
        len(ids) != len(configs)
        or len(programs) != len(ids)
        or {p.get("id") for p in programs} != ids
        or {p.get("id") for p in net.iter("tlLogic")} != ids
    ):
        raise ValueError("Signal inventory mismatch")
    report = {}
    for row in configs:
        sid = row["signal_id"]
        junction = net.find(f"junction[@id='{sid}']")
        links = sorted(
            (c for c in net.iter("connection") if c.get("tl") == sid),
            key=lambda c: int(c.get("linkIndex")),
        )
        requests = junction.findall("request")
        incoming = [c.get("from") for c in links]
        if (
            [int(c.get("linkIndex")) for c in links] != [0, 1]
            or len(set(incoming)) != 2
            or set(row["approaches"]) != set(incoming)
            or any(c.get("dir") != "s" for c in links)
            or sorted((r.get("index"), r.get("foes")) for r in requests)
            != [("0", "00"), ("1", "00")]
        ):
            raise ValueError(f"Reassess movement conflicts for {sid}")
        source = net.find(f"tlLogic[@id='{sid}']").findall("phase")
        fixed = next(p for p in programs if p.get("id") == sid).findall("phase")
        states = [p.get("state") for p in source]
        if (
            states != ["GG", "yy", "rr"]
            or states != [p.get("state") for p in fixed]
            or states != [p["state"] for p in row["phases"]]
            or row["valid_phase_indices"] != [0]
            or [p["index"] for p in row["phases"]] != [0, 1, 2]
        ):
            raise ValueError(f"Unexpected signal program for {sid}")
        times = [float(p.get("duration")) for p in source]
        plan_times = [float(p.get("duration")) for p in fixed]
        if (
            times != [p["duration_s"] for p in row["phases"]]
            or times[1:] != plan_times[1:]
            or min(plan_times) <= 0
        ):
            raise ValueError(f"Unexpected clearance at {sid}")
        tags = {t.get("k"): t.get("v") for t in nodes[sid].findall("tag")}
        report[sid] = dict(
            approaches=incoming,
            states=states,
            source_s=times,
            fixed_s=plan_times,
            source_tags=tags,
            foes=["00", "00"],
        )
    return report


def critical_demands(inventory, samples):
    """Use the larger mean directional rate for concurrent single-lane movements."""
    if not samples:
        raise ValueError("Missing edge observations")
    output = []
    for sid, item in inventory.items():
        rates = {edge: mean(sample[edge] for sample in samples) * 4 for edge in item["approaches"]}
        if any(rate < 0 for rate in rates.values()):
            raise ValueError("Invalid approach volume")
        item["mean_hourly_entries"] = rates
        output.append(
            dict(
                traffic_light_id=sid,
                program_id="0",
                phase_index=0,
                flow_veh_per_hour=max(rates.values()),
            )
        )
    return output


def observe(directory, seed, inventory):
    """Record boundary crossings and on-edge departures separately, on untouched inputs."""
    folder = directory / f"observation-{seed}"
    folder.mkdir()
    edges = sorted({e for i in inventory.values() for e in i["approaches"]})
    extra = ET.Element("additional")
    ET.SubElement(
        extra,
        "edgeData",
        id="entries",
        file="counts.xml",
        begin="0",
        end="900",
        period="900",
        edges=" ".join(edges),
        excludeEmpty="false",
    )
    definition = folder / "measure.add.xml"
    ET.ElementTree(extra).write(definition)
    with (folder / "sumo.log").open("w") as log:
        subprocess.run(
            [
                "sumo",
                "-n",
                str(NETWORK),
                "-r",
                str(routes(seed)),
                "-a",
                f"{PLAN},{definition}",
                "--seed",
                str(seed),
                "--end",
                "1800",
                "--no-step-log",
                "--summary-output",
                str(folder / "summary.xml"),
            ],
            stdout=log,
            stderr=subprocess.STDOUT,
            check=True,
        )
    if not complete(ET.parse(folder / "summary.xml").getroot()[-1].attrib):
        raise ValueError(f"Invalid measurement run {seed}")
    (interval,) = ET.parse(folder / "counts.xml").findall("interval")
    rows = interval.findall("edge")
    if (
        float(interval.get("begin")) != 0
        or float(interval.get("end")) != 900
        or sorted(t.get("id") for t in rows) != edges
    ):
        raise ValueError("Incomplete measurement window")
    return {t.get("id"): int(t.attrib["entered"]) for t in rows}


def complete(last):
    required = dict(
        loaded=450,
        inserted=450,
        ended=450,
        arrived=450,
        running=0,
        waiting=0,
        teleports=0,
        collisions=0,
        discarded=0,
    )
    return float(last["time"]) == 1799 and all(int(last[k]) == v for k, v in required.items())


def review(directory, *, extra=()):
    directory.mkdir(exist_ok=False)
    inventory = topology()
    inputs = [NETWORK, SIGNALS, PLAN, OSM, Path(__file__), *map(Path, EXPERIMENT_SOURCES)]
    samples = {}
    for seed in TUNING_SEEDS:
        route = routes(seed)
        trips = route.with_suffix(".trips.xml")
        inputs.extend([route, trips])
        check_routes(route, NETWORK, count=450, period=2, trips=trips)
        samples[seed] = observe(directory, seed, inventory)
    demands = critical_demands(inventory, list(samples.values()))
    data = directory / "critical.json"
    data.write_text(json.dumps(demands, indent=2))
    proposal = directory / "proposal.add.xml"
    write_fixed_time_additional(NETWORK, data, proposal)
    topology(plan=proposal)
    geometry = directory / "geometry"
    build(geometry, extra=extra)
    report = dict(
        status="diagnostic only",
        extra=extra,
        signals=inventory,
        observations=samples,
        inputs={f.name: digest(f) for f in inputs},
        plan_sha256=digest(proposal),
        candidate_sha256=digest(geometry / "candidate.net.xml"),
        runs=[],
    )

    def save():
        (directory / "review.json").write_text(json.dumps(report, indent=2))

    save()
    for label in ("control", "candidate"):
        net = geometry / f"{label}.net.xml"
        topology(network=net, plan=proposal)
        for seed in TUNING_SEEDS:
            route = routes(seed)
            check_routes(route, net, count=450, period=2, trips=route.with_suffix(".trips.xml"))
            for policy in ("fixed", "vyro"):
                case = directory / f"{label}-{seed}-{policy}"
                record = dict(network=label, seed=seed, policy=policy)
                try:
                    run_headless(
                        network_file=net,
                        routes_file=route,
                        signals_file=SIGNALS,
                        seed=seed,
                        end_s=1800,
                        policy=policy,
                        additional_files=proposal,
                        evidence_dir=case,
                    )
                except RuntimeError as exc:
                    record["error"] = str(exc)
                report["runs"].append(record)
                save()
                last = ET.parse(case / "summary.xml").getroot()[-1].attrib
                raw = case / "tripinfo.xml"
                ids = Counter(t.get("id") for t in ET.parse(raw).iter("tripinfo"))
                valid = (
                    complete(last)
                    and "error" not in record
                    and ids == Counter(str(i) for i in range(450))
                )
                record.update(
                    valid=valid,
                    completion=last,
                    trip_sha256=digest(raw),
                    metrics=summarize_tripinfo(raw),
                )
                save()
                print(case.name, valid, last["teleports"], flush=True)
    with (directory / "paired.csv").open("x", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow(["network", "seed", "policy", "valid", "teleports", "waiting", "timeLoss"])
        for row in report["runs"]:
            writer.writerow(
                [
                    row["network"],
                    row["seed"],
                    row["policy"],
                    row["valid"],
                    row["completion"]["teleports"],
                    row["metrics"]["waiting"],
                    row["metrics"]["timeLoss"],
                ]
            )
    if any(not r["valid"] for r in report["runs"] if r["network"] == "candidate"):
        raise ValueError("Diagnostic candidate failed")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    parser.add_argument("--extra", action="append", default=[], choices=["3111055274","311027586"])
    args = parser.parse_args()
    review(args.directory, extra=tuple(args.extra))
