import csv
from pathlib import Path

import pytest

from sim.compare_headless_live import compare_metrics, read_metrics, write_report


def write_csv(path: Path, rows: list[list[object]]) -> None:
    with path.open("w", encoding="utf-8", newline="") as stream:
        writer = csv.writer(stream)
        writer.writerow([
            "scenario",
            "policy",
            "seed",
            "waiting",
            "timeLoss",
            "duration",
            "arrived",
        ])
        writer.writerows(rows)


def test_parity_report_passes_matching_kpis(tmp_path: Path) -> None:
    headless = tmp_path / "headless.csv"
    live = tmp_path / "live.csv"
    write_csv(headless, [["normal", "vyro", 100, 10, 20, 80, 450]])
    write_csv(live, [["normal", "vyro", 100, 10.5, 20.5, 81, 450]])

    mismatches = compare_metrics(read_metrics(headless), read_metrics(live), tolerance=0.10)

    assert mismatches == []


def test_parity_report_rejects_missing_match(tmp_path: Path) -> None:
    headless = tmp_path / "headless.csv"
    live = tmp_path / "live.csv"
    write_csv(headless, [["normal", "vyro", 100, 10, 20, 80, 450]])
    write_csv(live, [["normal", "vyro", 101, 10, 20, 80, 450]])

    with pytest.raises(ValueError, match="do not match"):
        compare_metrics(read_metrics(headless), read_metrics(live), tolerance=0.10)


def test_parity_report_writes_diagnostic(tmp_path: Path) -> None:
    output = tmp_path / "parity.json"
    write_report(
        output,
        headless_path=tmp_path / "headless.csv",
        live_path=tmp_path / "live.csv",
        tolerance=0.10,
        mismatches=[
            {
                "scenario": "normal",
                "policy": "vyro",
                "seed": 100,
                "metric": "waiting",
                "headless": 10.0,
                "live": 15.0,
                "relative_difference": 0.5,
            }
        ],
    )

    assert '"pass": false' in output.read_text(encoding="utf-8")
