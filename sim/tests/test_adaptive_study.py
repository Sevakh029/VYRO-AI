import xml.etree.ElementTree as ET

import pytest

from sim.adaptive_study import BASE, CHECK, LANES, SITE, program, splits
from sim.check_adaptive import compare


def sample():
    tree = ET.Element("net")
    node = ET.SubElement(tree, "junction", id=SITE, incLanes=" ".join(LANES),
                         intLanes=" ".join(f":movement_{i}" for i in range(9)))
    for i in range(9):
        ET.SubElement(node, "request", index=str(i), foes="000000000")
        source = LANES[i // 3].rsplit("_", 1)[0]
        ET.SubElement(tree, "connection", tl=SITE, linkIndex=str(i),
                      via=f":movement_{i}", fromLane="0", **{"from": source})
    return tree


def test_separate_nominal_minimum_and_conflicting_links():
    tree = sample()
    data, safety = program(tree, BASE)
    assert data["phases"][0]["duration_s"] == 18
    assert safety.phases[0].minimum_green_s == 10
    assert [p["state"] for p in data["phases"][::3]] == [
        "GGGrrrrrr", "rrrGGGrrr", "rrrrrrGGG",
    ]
    tree.find("junction/request").set("foes", "000000010")
    with pytest.raises(ValueError, match="conflicting"):
        program(tree, BASE)


def test_disallow_broken_link_mapping_or_short_green():
    tree = sample()
    tree.find("connection").set("linkIndex", "4")
    with pytest.raises(ValueError, match="mapping"):
        program(tree, BASE)
    with pytest.raises(ValueError):
        program(sample(), (9, 20, 20))
    for budget in (30, 39, 54, 66, 90):
        allocation = splits([100, 1, 0], budget)
        assert sum(allocation) == budget and 10 <= min(allocation) <= max(allocation) <= 30


def test_incomplete_pairs_cannot_appear_in_primary_comparison():
    rows = {(s, policy): dict(valid=True, timeLoss=1, waiting=1, depart_delay=0)
            for s in CHECK for policy in ("short", "adaptive", "replay", "priority")}
    rows[CHECK[0], "adaptive"]["timeLoss"] = 2
    assert compare(rows, "short")["short"]["timeLoss"]["higher_on"] == [CHECK[0]]
    rows[CHECK[1], "short"]["valid"] = False
    with pytest.raises(ValueError, match="invalid"):
        compare(rows, "short")
    del rows[CHECK[1], "short"]
    with pytest.raises(ValueError, match="missing"):
        compare(rows, "short")
