import json

import pytest

from sim.webster_demands_from_fcd import measure


def test_measure_counts_edge_entries_only(tmp_path):
    signals = tmp_path / "signals.json"
    signals.write_text(
        json.dumps(
            [
                {
                    "signal_id": "s",
                    "approaches": ["test_edge"],
                    "phases": [{"index": 0, "state": "G"}],
                }
            ]
        )
    )
    trace = tmp_path / "trace.xml"
    lanes = ["other_0", "test_edge_0", "test_edge_1", "other_0"]
    trace.write_text(
        "<fcd-export>"
        + "".join(
            f'<timestep time="{t}"><vehicle id="v" lane="{lane}"/></timestep>'
            for t, lane in enumerate(lanes)
        )
        + "</fcd-export>"
    )
    assert measure(trace, signals, 4)[0]["flow_veh_per_hour"] == 900
    with pytest.raises(ValueError, match="Incomplete"):
        measure(trace, signals, 5)
    trace.write_text(trace.read_text().replace('time="2"', 'time="3"'))
    with pytest.raises(ValueError, match="consecutive"):
        measure(trace, signals, 4)
