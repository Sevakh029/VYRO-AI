import json
from pathlib import Path

import pytest

from sim.review_baseline import SIGNALS, complete, critical_demands, topology
from sim.route_checks import check_routes


def test_conflict_free_pilot_has_only_one_joint_green():
    inventory = topology()
    assert len(inventory) == 9
    assert sum(s["source_tags"].get("highway") == "crossing" for s in inventory.values()) == 4
    assert all(s["states"] == ["GG", "yy", "rr"] for s in inventory.values())


def test_never_promote_a_clearance_to_a_competing_green(tmp_path):
    settings = json.loads(SIGNALS.read_bytes())
    settings[0]["valid_phase_indices"].append(1)
    bad = tmp_path / "signals.json"
    bad.write_text(json.dumps(settings))
    with pytest.raises(ValueError, match="signal program"):
        topology(signals=bad)


def test_critical_volume_is_max_of_directional_means():
    signals = {"x": {"approaches": ["a", "b"]}}
    rows = critical_demands(signals, [{"a": 40, "b": 80}, {"a": 90, "b": 20}])
    assert rows[0]["flow_veh_per_hour"] == 260
    assert signals["x"]["mean_hourly_entries"] == {"a": 260, "b": 200}
    with pytest.raises(ValueError):
        critical_demands(signals, [])


@pytest.mark.parametrize(
    "key,value",
    [
        ("time", 1798),
        ("arrived", 449),
        ("teleports", 1),
        ("collisions", 1),
        ("discarded", 1),
        ("waiting", 1),
    ],
)
def test_completion_requires_the_full_clean_horizon(key, value):
    last = dict(
        time=1799,
        arrived=450,
        loaded=450,
        inserted=450,
        running=0,
        waiting=0,
        ended=450,
        collisions=0,
        teleports=0,
        discarded=0,
    )
    assert complete(last)
    last[key] = value
    assert not complete(last)


@pytest.mark.parametrize("fault", ["missing", "restricted", "loop", "broken", "none"])
def test_internal_lane_chain(tmp_path: Path, fault):
    net = tmp_path / "net.xml"
    route = tmp_path / "routes.xml"
    via = "missing" if fault == "missing" else ":i_0"
    permit = 'disallow="passenger"' if fault == "restricted" else ""
    end = "a" if fault == "broken" else "b"
    next_lane = 'via=":i_0"' if fault == "loop" else ""
    net.write_text(
        '<net><edge id="a"><lane index="0"/></edge><edge id="b"><lane index="0"/></edge>'
        f'<edge id=":i" function="internal"><lane id=":i_0" index="0" {permit}/></edge>'
        f'<connection from="a" fromLane="0" to="b" toLane="0" via="{via}"/>'
        f'<connection from=":i" fromLane="0" to="{end}" toLane="0" {next_lane}/></net>'
    )
    route.write_text('<routes><vehicle id="0" depart="0"><route edges="a b"/></vehicle></routes>')
    if fault == "none":
        assert check_routes(route, net, count=1, period=2) == 1
    else:
        with pytest.raises(ValueError, match="Disconnected"):
            check_routes(route, net, count=1, period=2)


def test_additional_junction_review_is_explicit_and_narrow():
    import xml.etree.ElementTree as ET

    from sim.propose_junction import NETWORK, changes

    tree = ET.parse(NETWORK)
    default = changes(tree)
    expanded = changes(tree, extra=("3111055274",))
    assert len(default) == 2 and len(expanded) == 3
    assert {link.get("from") for link in expanded} - {
        link.get("from") for link in default
    } == {"23635021#0"}
    assert all(link.get("contPos") == "0" for link in expanded)
    with pytest.raises(ValueError, match="Unexpected review"):
        changes(tree, extra=("unreviewed",))
