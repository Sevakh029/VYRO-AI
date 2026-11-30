import csv
from pathlib import Path

import pytest

from sim.build_comparison_csv import build_comparison_csv


def test_comparison_csv_reads_both_policies_for_each_required_seed(
    tmp_path: Path,
) -> None:
    for seed in (100, 101, 102):
        run_dir = tmp_path / "input" / f"d04_webster_seed{seed}"
        run_dir.mkdir(parents=True)
        for filename, waiting in (("metrics.csv", seed / 10), ("vyro_metrics.csv", seed / 20)):
            (run_dir / filename).write_text(
                "waiting,timeLoss,duration,arrived\n"
                f"{waiting},22.5,82.0,450\n",
                encoding="utf-8",
            )

    output = tmp_path / "public" / "mvp-results.csv"
    assert build_comparison_csv(tmp_path / "input", output) == 6
    with output.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))

    assert len(rows) == 6
    assert {row["policy"] for row in rows} == {"fixed", "vyro"}
    assert {row["seed"] for row in rows} == {"100", "101", "102"}


def test_comparison_csv_rejects_missing_or_empty_run_metrics(tmp_path: Path) -> None:
    run_dir = tmp_path / "input" / "d04_webster_seed100"
    run_dir.mkdir(parents=True)
    (run_dir / "metrics.csv").write_text(
        "waiting,timeLoss,duration,arrived\n1,2,3,10\n",
        encoding="utf-8",
    )
    (run_dir / "vyro_metrics.csv").write_text(
        "waiting,timeLoss,duration,arrived\n1,2,3,0\n",
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="no completed trips"):
        build_comparison_csv(tmp_path / "input", tmp_path / "output.csv")
