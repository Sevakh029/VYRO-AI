import time
import xml.etree.ElementTree as ET
from inspect import signature

import pytest

from scripts.load_test_mqtt import paced_batches
from scripts.verify_candidate import PORTS, validate
from sim.propose_junction import NETWORK, changes, invariants


def test_pacing_clock_uses_same_fine_timebase_as_measurement():
    clock = signature(paced_batches).parameters["clock"].default
    assert clock is time.perf_counter
    assert time.get_clock_info("perf_counter").monotonic


def test_turn_proposal_is_limited_to_short_waiting_areas():
    original = ET.parse(NETWORK)
    before = invariants(original)
    assert {x.get("from") for x in changes(original)} == {"487117469#12", "-487117469#13"}
    assert all(x.get("contPos") == "0" for x in changes(original))
    assert invariants(original) == before
    original.find(".//lane[@id=':629916541_2_0']").set("length", "10")
    with pytest.raises(ValueError, match="two short"):
        changes(original)


def test_isolation_rejects_extra_port_and_shared_database():
    project = "vyroqa123456789abc"
    config = {
        "name": project,
        "services": {
            name: {
                "container_name": f"{project}-{name}",
                "ports": [{"host_ip": "127.0.0.1", "published": host, "target": port}],
            }
            for name, (host, port) in PORTS.items()
        },
        "volumes": {s: {"name": f"{project}_{s}"} for s in ("backend-data", "mosquitto-data")},
    }
    validate(config, project)
    ports = config["services"]["backend"]["ports"]
    ports.append({"host_ip": "127.0.0.1", "published": 8000, "target": 8000})
    with pytest.raises(ValueError, match="Unsafe binding"):
        validate(config, project)
    ports.pop()
    config["volumes"]["backend-data"]["name"] = "vyro_backend-data"
    with pytest.raises(ValueError, match="shared volume"):
        validate(config, project)
