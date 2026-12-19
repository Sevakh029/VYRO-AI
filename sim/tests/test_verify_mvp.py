import json

import pytest

from sim import verify_mvp as audit
from sim.run_tuning_matrix import write_tuning_summary


@pytest.fixture
def archive(tmp_path, monkeypatch):
    monkeypatch.setattr(audit, "TUNING_SEEDS", (102,))
    monkeypatch.setattr(audit, "git_revision", lambda root: "test-revision")
    route = tmp_path / "routes/normal_seed102.rou.xml"
    route.parent.mkdir()
    net = tmp_path / "fixture.net.xml"
    net.write_text('<net><edge id="a"><lane index="0"/></edge></net>')
    monkeypatch.setitem(audit.INPUTS, "network", net)
    route.write_text("<routes>" + "".join(
        f'<vehicle id="{i}" depart="{2*i}"><route edges="a"/></vehicle>' for i in range(450)
    ) + "</routes>")
    route.with_suffix(".trips.xml").write_text("<routes>" + "".join(
        f'<trip id="{i}" depart="{2*i}" from="a" to="a"/>' for i in range(450)
    ) + "</routes>")
    inputs = {k: audit.sha(p) for k, p in audit.INPUTS.items()}
    sources = {k: audit.sha(audit.ROOT / k) for k in audit.EXPERIMENT_SOURCES}
    for policy in audit.POLICIES:
        folder = tmp_path / f"normal_{policy}_seed102"
        folder.mkdir()
        trips = folder / "tripinfo.xml"
        trips.write_text(
            "<tripinfos>"
            + "".join(
                f'<tripinfo id="{i}" waitingTime="1" timeLoss="2" duration="3" arrival="20"/>'
                for i in range(450)
            )
            + "</tripinfos>"
        )
        summary = folder / "summary.xml"
        counts = dict(
            loaded=450, inserted=450, ended=450, running=0, waiting=0, teleports=0, collisions=0
        )
        attrs = " ".join(f'{k}="{v}"' for k, v in counts.items())
        summary.write_text(
            f'<summary><step time="1799" arrived="450" discarded="0" {attrs}/></summary>'
        )
        completion = dict(
            summary=counts, summary_sha256=audit.sha(summary), tripinfo_sha256=audit.sha(trips)
        )
        (folder / "completion.json").write_text(json.dumps(completion))
        meta = dict(
            policy=policy,
            seed=102,
            scenario="normal",
            end_s=1800,
            run_id=folder.name,
            completion_evidence=completion,
            git_revision="test-revision",
            input_sha256=dict(inputs, routes=audit.sha(route)),
            source_sha256=sources,
        )
        (folder / "run.json").write_text(json.dumps(meta))
        (folder / "metrics.csv").write_text("waiting,timeLoss,duration,arrived\n1,2,3,450\n")
    write_tuning_summary(tmp_path)
    return tmp_path


def test_valid_archive_is_recomputed(archive):
    assert audit.verify(archive)["trips"] == 900


@pytest.mark.parametrize(
    "problem", ["missing", "duplicate", "metric", "aggregate", "route", "raw", "source", "revision"]
)
def test_refuses_mismatched_evidence(archive, problem):
    path = archive / "matrix.csv"
    lines = path.read_text().splitlines(True)
    run = archive / "normal_fixed_seed102"
    if problem == "missing":
        path.write_text("".join(lines[:-1]))
    elif problem == "duplicate":
        path.write_text("".join(lines + lines[-1:]))
    elif problem in ("metric", "aggregate"):
        if problem == "aggregate":
            path = archive / "aggregate.csv"
        path.write_text(path.read_text().replace(",1.0,", ",9.0,"))
    elif problem in ("route", "raw"):
        path = (
            run / "tripinfo.xml" if problem == "raw" else archive / "routes/normal_seed102.rou.xml"
        )
        path.write_text(path.read_text() + "\n")
    else:
        path = run / "run.json"
        meta = json.loads(path.read_text())
        if problem == "source":
            meta["source_sha256"].pop("controller/src/vyro_controller/state.py")
        else:
            meta["git_revision"] = "wrong"
        path.write_text(json.dumps(meta))
    with pytest.raises(ValueError):
        audit.verify(archive)


def test_tuning_notes_reject_stale_seed_or_wrong_deviation():
    rows = [
        {"policy": policy, "seed": str(seed), "waiting": str(seed - 100), "timeLoss": "1"}
        for policy in ("fixed", "vyro")
        for seed in range(100, 110)
    ]
    notes = """| Fixed | 2.0000 \u00b1 1.5811 | 1.0000 \u00b1 0.0000 |
| VYRO | 2.0000 \u00b1 1.5811 | 1.0000 \u00b1 0.0000 |
| 102 | 2.0000 s | 2.0000 s | 1.0000 s | 1.0000 s |
| Fixed | 4.5000 \u00b1 2.8723 | 1.0000 \u00b1 0.0000 |
| VYRO | 4.5000 \u00b1 2.8723 | 1.0000 \u00b1 0.0000 |"""
    audit.check_tuning_notes(rows, notes)
    for stale in ("2.0000 s", "1.5811", "2.8723"):
        with pytest.raises(ValueError, match="Tuning notes disagree"):
            audit.check_tuning_notes(rows, notes.replace(stale, "0.0000"))
