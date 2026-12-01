from pathlib import Path

import pytest

from sim.tripinfo_to_metrics import summarize_tripinfo


def test_tripinfo_summary_rejects_unfinished_trips(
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

    with pytest.raises(ValueError, match="unfinished"):
        summarize_tripinfo(tripinfo_file)


def test_tripinfo_summary_rejects_missing_metric_fields(tmp_path: Path) -> None:
    tripinfo_file = tmp_path / "tripinfo.xml"
    tripinfo_file.write_text(
        '<tripinfos><tripinfo id="vehicle-1" timeLoss="4" '
        'duration="10" arrival="12"/></tripinfos>',
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="missing waitingTime"):
        summarize_tripinfo(tripinfo_file)


def test_tripinfo_summary_rejects_arrival_minus_one(
    tmp_path: Path,
) -> None:
    tripinfo_file = tmp_path / "tripinfo.xml"
    tripinfo_file.write_text(
        '<tripinfos><tripinfo id="unfinished" waitingTime="2" '
        'timeLoss="4" duration="10" arrival="-1"/></tripinfos>',
        encoding="utf-8",
    )

    with pytest.raises(ValueError, match="arrival"):
        summarize_tripinfo(tripinfo_file)
