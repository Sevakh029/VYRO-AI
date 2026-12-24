from __future__ import annotations

import json
from datetime import UTC, datetime, timedelta
from urllib.request import Request

import pytest
from fastapi.testclient import TestClient
from vyro_backend.app import app, traffic_state
from vyro_backend.llm_advisor import (
    AdvisorUnavailableError,
    LocalOllamaAdvisor,
    TrafficAdvisory,
)
from vyro_backend.schemas import IntersectionState


class _FakeResponse:
    def __init__(self, value: dict[str, object]) -> None:
        self._body = json.dumps(value).encode("utf-8")

    def __enter__(self) -> _FakeResponse:
        return self

    def __exit__(self, *_args: object) -> None:
        return None

    def read(self, _size: int) -> bytes:
        return self._body


def test_advisor_uses_local_model_and_maps_only_allowed_focus(monkeypatch) -> None:
    calls: list[Request] = []

    def fake_urlopen(request: Request, timeout: float) -> _FakeResponse:
        assert timeout == 15
        calls.append(request)
        return _FakeResponse(
            {
                "response": json.dumps(
                    {
                        "congestion_level": "moderate",
                        "focus_signal": "S1",
                        "basis": "largest_queue",
                    }
                )
            }
        )

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    advisor = LocalOllamaAdvisor("http://127.0.0.1:11434")

    result = advisor.advise([("signal-1", 8), ("signal-2", 3)])

    assert result.model == "llama3.2:1b"
    assert result.focus_signal_id == "signal-1"
    assert result.advisory_only is True
    assert result.observed_signal_count == 2
    assert calls[0].full_url == "http://127.0.0.1:11434/api/generate"
    request_payload = json.loads(calls[0].data.decode("utf-8"))
    assert request_payload["format"] == "json"
    assert "signal-1" not in request_payload["prompt"]
    assert "commands" in request_payload["prompt"]


def test_advisor_rejects_remote_model_urls() -> None:
    with pytest.raises(ValueError, match="local Ollama host"):
        LocalOllamaAdvisor("https://example.com")


def test_advisor_rejects_unrecognized_model_focus(monkeypatch) -> None:
    def fake_urlopen(_request: Request, timeout: float) -> _FakeResponse:
        assert timeout == 15
        return _FakeResponse(
            {
                "response": json.dumps(
                    {
                        "congestion_level": "high",
                        "focus_signal": "S9",
                        "basis": "largest_queue",
                    }
                )
            }
        )

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    advisor = LocalOllamaAdvisor("http://localhost:11434")

    with pytest.raises(AdvisorUnavailableError):
        advisor.advise([("signal-1", 8)])


def test_advisor_rejects_command_shaped_output(monkeypatch) -> None:
    def fake_urlopen(_request: Request, timeout: float) -> _FakeResponse:
        assert timeout == 15
        return _FakeResponse(
            {
                "response": json.dumps(
                    {
                        "congestion_level": "high",
                        "focus_signal": "S1",
                        "basis": "largest_queue",
                        "command": {"phase": 2},
                    }
                )
            }
        )

    monkeypatch.setattr("urllib.request.urlopen", fake_urlopen)
    advisor = LocalOllamaAdvisor("http://localhost:11434")

    with pytest.raises(AdvisorUnavailableError):
        advisor.advise([("signal-1", 8)])


def test_advisory_endpoint_requires_local_model_configuration(monkeypatch) -> None:
    monkeypatch.setattr("vyro_backend.app.llm_advisor", None)
    with TestClient(app) as client:
        response = client.post("/ai/advisory")

    assert response.status_code == 503
    assert response.json()["detail"] == "Local AI advisor is not configured"


def test_advisory_endpoint_uses_fresh_counts_without_controller_commands(
    monkeypatch,
) -> None:
    class FakeAdvisor:
        def advise(self, observations: list[tuple[str, int]]) -> TrafficAdvisory:
            assert observations == [("signal-1", 7)]
            return TrafficAdvisory(
                model="local-test",
                congestion_level="moderate",
                focus_signal_id="signal-1",
                basis="largest_queue",
                observed_signal_count=1,
            )

    traffic_state.reset()
    traffic_state.receive_intersection(
        IntersectionState(
            intersection_id="signal-1",
            phase_id=0,
            time_in_phase_s=12,
            detector_counts={"north": 1},
            timestamp=datetime.now(UTC),
            lane_queue_counts={"north": 4, "south": 3},
        )
    )
    monkeypatch.setattr("vyro_backend.app.llm_advisor", FakeAdvisor())
    try:
        with TestClient(app) as client:
            response = client.post("/ai/advisory")
    finally:
        traffic_state.reset()

    assert response.status_code == 200
    assert response.json() == {
        "model": "local-test",
        "congestion_level": "moderate",
        "focus_signal_id": "signal-1",
        "basis": "largest_queue",
        "observed_signal_count": 1,
        "advisory_only": True,
    }


def test_advisory_endpoint_rejects_missing_or_stale_counts(monkeypatch) -> None:
    class FakeAdvisor:
        def advise(self, _observations: list[tuple[str, int]]) -> TrafficAdvisory:
            raise AssertionError("advisor must not run without fresh observations")

    traffic_state.reset()
    monkeypatch.setattr("vyro_backend.app.llm_advisor", FakeAdvisor())
    try:
        with TestClient(app) as client:
            response = client.post("/ai/advisory")
    finally:
        traffic_state.reset()

    assert response.status_code == 409
    assert response.json()["detail"] == "No fresh detector-count observations are available"


def test_advisory_endpoint_rejects_stale_detector_counts(monkeypatch) -> None:
    class FakeAdvisor:
        def advise(self, _observations: list[tuple[str, int]]) -> TrafficAdvisory:
            raise AssertionError("advisor must not run with stale observations")

    traffic_state.reset()
    traffic_state.receive_intersection(
        IntersectionState(
            intersection_id="signal-1",
            phase_id=0,
            time_in_phase_s=12,
            detector_counts={"north": 4},
            timestamp=datetime.now(UTC) - timedelta(seconds=10),
        )
    )
    monkeypatch.setattr("vyro_backend.app.llm_advisor", FakeAdvisor())
    try:
        with TestClient(app) as client:
            response = client.post("/ai/advisory")
    finally:
        traffic_state.reset()

    assert response.status_code == 409
