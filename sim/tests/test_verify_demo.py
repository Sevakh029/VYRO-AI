import json

import pytest

from sim.verify_demo import compare, demo_reference, window


def test_wrong_source_revision_cannot_authorize_a_reference(tmp_path, monkeypatch):
    monkeypatch.setattr("sim.verify_demo.git_revision", lambda _: "candidate")
    meta = dict(scenario="normal", seed=102, policy="vyro", end_s=1800, git_revision="other")
    (tmp_path / "run.json").write_text(json.dumps(meta))
    with pytest.raises(ValueError, match="source or revision"):
        compare(tmp_path, tmp_path, tmp_path, tmp_path)


def test_window_compares_only_completed_arrivals_before_cutoff(tmp_path):
    path = tmp_path / "trips.xml"

    def trip(key, arrival):
        return (
            f'<tripinfo id="{key}" arrival="{arrival}" duration="4" '
            'waitingTime="0" timeLoss="0.5"/>'
        )

    path.write_text("<tripinfos>" + trip("a", 599) + trip("b", 600) + "</tripinfos>")
    assert list(window(path, live=False)) == ["a"]
    with pytest.raises(ValueError, match="outside"):
        window(path, live=True)
    path.write_text("<tripinfos>" + trip("a", 599) * 2 + "</tripinfos>")
    with pytest.raises(ValueError, match="Duplicate"):
        window(path, live=True)
    path.write_text("<tripinfos>" + trip("a", "nan") + "</tripinfos>")
    with pytest.raises(ValueError, match="Invalid"):
        window(path, live=True)


def test_current_demo_reference_keeps_historical_directory(tmp_path):
    old = tmp_path / "results/demo-reference/normal_vyro_seed102"
    old.mkdir(parents=True)
    assert demo_reference(tmp_path, "candidate") == old
    new = old.parent / "candidate" / old.name
    new.mkdir(parents=True)
    assert demo_reference(tmp_path, "candidate") == new
    assert demo_reference(tmp_path, "previous") == old
