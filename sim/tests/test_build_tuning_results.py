import json
from pathlib import Path

import pytest

from sim.build_tuning_results import build_tuning_results


def _write_run(
    root: Path,
    scenario: str,
    policy: str,
    seed: int,
) -> None:
    run_dir = root / f"{scenario}_{policy}_seed{seed}"
    run_dir.mkdir(parents=True)
    (run_dir / "metrics.csv").write_text(
        "waiting,timeLoss,duration,arrived\n"
        f"{seed / 10},22.5,82.0,450\n",
        encoding="utf-8",
    )
    (run_dir / "run.json").write_text(
        json.dumps({"scenario": scenario, "policy": policy, "seed": seed}),
        encoding="utf-8",
    )


def test_build_tuning_results_aggregates_normal_and_heavy(tmp_path: Path) -> None:
    results = tmp_path / "results"
    for scenario in ("normal", "heavy"):
        for seed in (100, 101):
            for policy in ("fixed", "vyro"):
                _write_run(results, scenario, policy, seed)

    summary = build_tuning_results(
        results_root=results,
        output_dir=tmp_path / "tuning",
        seeds=(100, 101),
    )

    assert set(summary["scenarios"]) == {"normal", "heavy"}
    comparison = (tmp_path / "tuning" / "comparison.csv")
    assert comparison.is_file()
    assert len(comparison.read_text(encoding="utf-8").splitlines()) == 9
    assert (tmp_path / "tuning" / "aggregate.json").is_file()


def test_build_tuning_results_rejects_unarchived_seed(tmp_path: Path) -> None:
    with pytest.raises(ValueError, match="TUNING_SEEDS"):
        build_tuning_results(
            results_root=tmp_path,
            output_dir=tmp_path / "output",
            seeds=(1000,),
        )


def test_build_tuning_results_rejects_missing_source_csv(tmp_path: Path) -> None:
    with pytest.raises(FileNotFoundError, match="Missing source metrics CSV"):
        build_tuning_results(
            results_root=tmp_path,
            output_dir=tmp_path / "output",
            seeds=(100,),
        )
