from pathlib import Path

import pytest

from sim.measure_live_headless_parity import compare_metrics


def _write_metrics(path: Path, waiting: str = "12.5") -> None:
    path.write_text(
        "waiting,timeLoss,duration,arrived\n"
        f"{waiting},18.25,75.0,60\n",
        encoding="utf-8",
    )


def _write_tripinfo(path: Path) -> None:
    trips = "".join(
        f'<tripinfo id="{index}" waitingTime="12.5" '
        'timeLoss="18.25" duration="75.0" arrival="80.0"/>'
        for index in range(60)
    )
    path.write_text(f"<tripinfos>{trips}</tripinfos>", encoding="utf-8")


def test_live_headless_parity_accepts_identical_metrics(tmp_path: Path) -> None:
    headless = tmp_path / "headless.csv"
    live = tmp_path / "tripinfo.xml"
    _write_metrics(headless)
    _write_tripinfo(live)

    result = compare_metrics(headless, live)

    assert result["pass"] is True
    assert result["differences"] == {
        "waiting": 0.0,
        "timeLoss": 0.0,
        "duration": 0.0,
        "arrived": 0.0,
    }


def test_live_headless_parity_rejects_metric_difference(tmp_path: Path) -> None:
    headless = tmp_path / "headless.csv"
    live = tmp_path / "tripinfo.xml"
    _write_metrics(headless, waiting="12.5000001")
    _write_tripinfo(live)

    with pytest.raises(ValueError, match="parity mismatch for waiting"):
        compare_metrics(headless, live)


@pytest.mark.parametrize("invalid", [float("inf"), float("nan"), -1.0])
def test_parity_does_not_accept_invalid_tolerance(tmp_path, invalid):
    with pytest.raises(ValueError, match="tolerance"):
        compare_metrics(tmp_path / "a", tmp_path / "b", absolute_tolerance=invalid)


def test_parity_rejects_fractional_arrivals(tmp_path):
    headless = tmp_path / "headless.csv"
    live = tmp_path / "live.xml"
    _write_metrics(headless)
    _write_tripinfo(live)
    headless.write_text(headless.read_text().replace(",60", ",60.5"))
    with pytest.raises(ValueError, match="fractional"):
        compare_metrics(headless, live)
