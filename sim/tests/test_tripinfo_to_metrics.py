import csv
from pathlib import Path

import pytest

from sim.tripinfo_to_metrics import summarize_tripinfo, write_metrics_csv


def test_tripinfo_summary_averages_completed_trips_and_counts_arrivals(
    tmp_path: Path,
) -> None:
    tripinfo_file = tmp_path / "tripinfo.xml"
    tripinfo_file.write_text(
        '<tripinfos>'
        '<tripinfo id="arrived-1" waitingTime="2" timeLoss="4" '
        'duration="10" arrival="12"/>'
        '<tripinfo id="arrived-2" waitingTime="6" timeLoss="8" '
        'duration="20" arrival="22"/>'
        '<tripinfo id="unfinished" waitingTime="100" timeLoss="100" '
        'duration="100"/>'
        "</tripinfos>",
        encoding="utf-8",
    )

    output_file = tmp_path / "results" / "metrics.csv"
    metrics = write_metrics_csv(tripinfo_file, output_file)

    assert metrics == {
        "waiting": 4.0,
        "timeLoss": 6.0,
        "duration": 15.0,
        "arrived": 2,
    }
    with output_file.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    assert rows == [
        {
            "waiting": "4.0",
            "timeLoss": "6.0",
            "duration": "15.0",
            "arrived": "2",
        }
    ]


def test_tripinfo_summary_rejects_missing_metric_fields(tmp_path: Path) -> None:
    tripinfo_file = tmp_path / "tripinfo.xml"
    tripinfo_file.write_text(
        '<tripinfos><tripinfo id="vehicle-1" timeLoss="4" '
        'duration="10" arrival="12"/></tripinfos>',
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="missing waitingTime"):
        summarize_tripinfo(tripinfo_file)


def test_tripinfo_summary_leaves_means_empty_when_no_trip_arrived(
    tmp_path: Path,
) -> None:
    tripinfo_file = tmp_path / "tripinfo.xml"
    tripinfo_file.write_text(
        '<tripinfos><tripinfo id="unfinished" waitingTime="2" '
        'timeLoss="4" duration="10"/></tripinfos>',
        encoding="utf-8",
    )

    assert summarize_tripinfo(tripinfo_file) == {
        "waiting": None,
        "timeLoss": None,
        "duration": None,
        "arrived": 0,
    }
