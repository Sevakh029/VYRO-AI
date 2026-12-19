"""Audit the final passenger demand, independently of randomTrips candidate warnings."""

from __future__ import annotations

import math
import xml.etree.ElementTree as ET
from pathlib import Path


def _passenger(lane: ET.Element) -> bool:
    allowed = lane.get("allow", "all").split()
    denied = lane.get("disallow", "").split()
    return bool({"passenger", "all"}.intersection(allowed)) and not (
        {"passenger", "all"}.intersection(denied)
    )


def check_routes(
    routes: Path, network: Path, *, count: int, period: float, trips: Path | None = None
) -> int:
    """Require a connected passenger path and the exact demand grid for each final ID."""
    if count <= 0 or not math.isfinite(period) or period <= 0:
        raise ValueError("Invalid demand grid")
    net = ET.parse(network).getroot()
    internal = {
        lane.get("id"): (edge.get("id"), lane.get("index"))
        for edge in net.findall("edge") if edge.get("function") == "internal"
        for lane in edge.findall("lane") if _passenger(lane) and lane.get("id")
    }
    continuations = {
        (c.get("from"), c.get("fromLane"), c.get("to"), c.get("toLane")): c
        for c in net.findall("connection") if c.get("from", "").startswith(":")
    }

    def traversable(link: ET.Element) -> bool:
        visited = set()
        while via := link.get("via"):
            if via in visited or via not in internal:
                return False
            visited.add(via)
            key = (*internal[via], link.get("to"), link.get("toLane"))
            following = continuations.get(key)
            if following is None or not _passenger(following):
                return False
            link = following
        return True

    lanes = {
        (edge.get("id"), lane.get("index"))
        for edge in net.findall("edge")
        if edge.get("function") != "internal"
        for lane in edge.findall("lane")
        if _passenger(lane)
    }
    roads = {edge for edge, _ in lanes}
    turns = {
        (link.get("from"), link.get("to"))
        for link in net.findall("connection")
        if (link.get("from"), link.get("fromLane")) in lanes
        and (link.get("to"), link.get("toLane")) in lanes
        and _passenger(link) and traversable(link)
    }
    demand = ET.parse(routes).getroot()
    vehicles = demand.findall("vehicle")
    if demand.tag != "routes" or len(vehicles) != count or len(demand) != count:
        raise ValueError(f"Unexpected final demand in {routes.name}")
    expected = {}
    for index, vehicle in enumerate(vehicles):
        key = vehicle.get("id")
        depart = float(vehicle.attrib["depart"])
        if key != str(index) or not math.isclose(depart, index * period, rel_tol=0, abs_tol=0.005):
            raise ValueError(f"Unexpected ID or departure at {index}")
        route = vehicle.findall("route")
        if len(route) != 1:
            raise ValueError(f"Expected one explicit route for {key}")
        edges = route[0].get("edges", "").split()
        if not edges or not roads.issuperset(edges):
            raise ValueError(f"Invalid passenger edge for vehicle {key}")
        for a, b in zip(edges, edges[1:], strict=False):
            if (a, b) not in turns:
                raise ValueError(f"Disconnected turn for vehicle {key}: {a} to {b}")
        expected[key] = (depart, edges[0], edges[-1])
    if trips is not None:
        source = ET.parse(trips).getroot()
        if source.tag != "routes" or len(source) != count:
            raise ValueError("Unexpected source demand")
        requested = source.findall("trip")
        origins = {
            row.attrib["id"]: (float(row.attrib["depart"]), row.get("from"), row.get("to"))
            for row in requested
        }
        if len(requested) != count or origins != expected:
            raise ValueError("Validated trips and final route endpoints do not match")
    return len(vehicles)
