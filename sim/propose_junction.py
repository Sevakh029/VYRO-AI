"""Build a review-only alternative for two short internal left-turn waiting areas.

The canonical network, route files, signal timings and result folders stay untouched.
"""

from __future__ import annotations

import argparse
import hashlib
import json
import subprocess
import xml.etree.ElementTree as ET
from pathlib import Path

JUNCTION = "629916541"
NETWORK = Path("sim/net/yerevan_v0.net.xml")


def changes(tree: ET.ElementTree, *, extra: tuple[str, ...] = ()) -> ET.Element:
    targets = {JUNCTION: 2}
    if not set(extra) <= {"3111055274", "311027586"} or len(set(extra)) != len(extra):
        raise ValueError("Unexpected review junction")
    targets.update(dict.fromkeys(extra, 1))
    for key in targets:
        node = tree.find(f".//junction[@id='{key}']")
        if node is None or node.get("type") != "priority":
            raise ValueError(f"Unexpected junction type at {key}")
    lanes = {lane.attrib["id"]: float(lane.attrib["length"]) for lane in tree.iter("lane")}
    internal = {
        j.attrib["incLanes"].split()[0]
        for j in tree.iter("junction")
        if j.get("type") == "internal" and j.attrib["id"].split("_")[0][1:] in targets
    }
    result = ET.Element("connections")
    for link in tree.iter("connection"):
        via = link.get("via")
        if link.get("dir") == "l" and via in internal and lanes[via] < 5:
            targets[via.split("_")[0][1:]] -= 1
            attrs = {key: link.attrib[key] for key in ("from", "to", "fromLane", "toLane")}
            ET.SubElement(result, "connection", **attrs, contPos="0")
    if targets[JUNCTION]:
        raise ValueError(f"Expected two short internal left-turn waiting spaces at {JUNCTION}")
    if any(targets.values()):
        raise ValueError("Unexpected inventory of short internal left-turn waiting spaces")
    return result


def invariants(tree: ET.ElementTree) -> tuple:
    def rows(tag: str, keys: tuple[str, ...]) -> list:
        return sorted(
            tuple(item.get(k, "") for k in keys)
            for item in tree.iter(tag)
            if not item.get("from", item.get("id", "")).startswith(":")
        )

    priority = tree.find(f".//junction[@id='{JUNCTION}']")
    if priority is None or priority.get("type") != "priority":
        raise ValueError("Unexpected junction type")
    return (
        rows("edge", ("id", "from", "to", "priority")),
        rows("connection", ("from", "to", "fromLane", "toLane", "dir", "tl", "linkIndex")),
        sorted(ET.tostring(t) for t in tree.iter("tlLogic")),
        rows("request", ("index", "foes", "response")),
    )


def build(directory: Path, *, extra: tuple[str, ...] = ()) -> None:
    tree = ET.parse(NETWORK)
    patch = changes(tree, extra=extra)
    directory.mkdir(parents=True, exist_ok=False)
    connection = directory / "turns.con.xml"
    ET.ElementTree(patch).write(connection, encoding="utf-8", xml_declaration=True)
    files = [NETWORK, connection, Path(__file__)]
    for label in ("control", "candidate"):
        target = directory / f"{label}.net.xml"
        command = ["netconvert", "--sumo-net-file", str(NETWORK), "--output-file", str(target)]
        if label == "candidate":
            command.extend(["--connection-files", str(connection)])
        subprocess.run(command, check=True)
        if invariants(tree) != invariants(ET.parse(target)):
            raise ValueError(f"Unexpected network change in {label}")
        files.append(target)
    hashes = {file.name: hashlib.sha256(file.read_bytes()).hexdigest() for file in files}
    (directory / "hashes.json").write_text(json.dumps(hashes, indent=2), encoding="utf-8")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path)
    build(parser.parse_args().directory)
