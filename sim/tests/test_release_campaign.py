import json
from pathlib import Path

import pytest

from scripts import verify_release as release
from sim.review_baseline import SIGNALS
from sim.timing_control import fixed_cycle


@pytest.mark.parametrize("extra", [0, 1])
def test_timing_control_changes_only_green(extra):
    records = json.loads(SIGNALS.read_bytes())
    result = fixed_cycle(records, extra)
    assert len(result.findall("tlLogic")) == 9
    for signal in result.findall("tlLogic"):
        assert [phase.get("state") for phase in signal] == ["GG", "yy", "rr"]
        assert [float(phase.get("duration")) for phase in signal] == [81 + extra, 4, 5]


def test_timing_control_rejects_other_programs():
    records = json.loads(SIGNALS.read_bytes())
    records[0]["valid_phase_indices"].append(1)
    with pytest.raises(ValueError):
        fixed_cycle(records, 0)


def test_campaign_preflight_cannot_claim_engine_success(tmp_path, monkeypatch):
    calls = []

    def invoke(command, **kwargs):
        calls.append(command[3])
        Path(command[5]).write_text("test-project")

    monkeypatch.setattr(release.subprocess, "run", invoke)
    monkeypatch.setattr(release, "identity", lambda: {"head": "test", "worktree_sha256": "hash"})
    monkeypatch.setattr(release, "verify", lambda _: {})
    monkeypatch.setattr(release, "read_csv", lambda _: [])
    monkeypatch.setattr(release, "check_routes", lambda *a, **k: None)
    monkeypatch.setattr(release, "check_tuning_notes", lambda *a: None)
    monkeypatch.setattr(release, "validate_mode", lambda *a: {})
    monkeypatch.setattr(
        release,
        "benchmark_decide",
        lambda **k: dict(passed=True, threshold_ms=100, max_ms=1, p95_ms=0.5),
    )
    ref = tmp_path / "input.xml"
    ref.write_text("test")
    dest = tmp_path / "preflight"
    release.run(ref, dest, True)
    assert calls == ["config"]
    assert release.read(dest / "campaign.json")["status"] == "preflight_only"
    calls.clear()
    release.run(ref, tmp_path / "campaign", False)
    assert calls == ["config", "load", "fallback", "demo"]
    with pytest.raises(FileExistsError):
        release.run(ref, dest, False)


def test_campaign_fails_closed_on_worktree_drift(tmp_path, monkeypatch):
    versions = iter([{"head": "A", "worktree_sha256": "a"}, {"head": "A", "worktree_sha256": "b"}])
    monkeypatch.setattr(release, "identity", lambda: next(versions))
    monkeypatch.setattr(release, "verify", lambda _: {})
    monkeypatch.setattr(release, "read_csv", lambda _: [])
    monkeypatch.setattr(release, "check_routes", lambda *a, **k: None)
    monkeypatch.setattr(release, "check_tuning_notes", lambda *a: None)
    monkeypatch.setattr(
        release,
        "benchmark_decide",
        lambda **k: dict(passed=True, threshold_ms=100, max_ms=1, p95_ms=0.5),
    )
    ref = tmp_path / "input.xml"
    ref.write_text("test")
    dest = tmp_path / "drift"
    with pytest.raises((ValueError, RuntimeError), match="Worktree changed"):
        release.run(ref, dest, False)
    assert release.read(dest / "campaign.json")["status"] == "incomplete"
