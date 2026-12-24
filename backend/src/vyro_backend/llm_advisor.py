"""Local, non-actuating Ollama traffic advisory."""

from __future__ import annotations

import json
import urllib.error
import urllib.request
from collections.abc import Mapping, Sequence
from typing import Literal
from urllib.parse import urlsplit

from pydantic import BaseModel, ConfigDict, Field

CongestionLevel = Literal["low", "moderate", "high", "unknown"]
AdvisoryBasis = Literal["largest_queue", "balanced_queues", "insufficient_data"]


class TrafficAdvisory(BaseModel):
    """Constrained, informational model output; contains no signal command fields."""

    model_config = ConfigDict(extra="forbid", strict=True)

    model: str
    congestion_level: CongestionLevel
    focus_signal_id: str | None
    basis: AdvisoryBasis
    observed_signal_count: int = Field(ge=1)
    advisory_only: Literal[True] = True


class AdvisorUnavailableError(RuntimeError):
    """The configured local model could not return a valid advisory."""


class LocalOllamaAdvisor:
    def __init__(
        self,
        base_url: str,
        model: str = "llama3.2:1b",
        timeout_s: float = 15.0,
    ) -> None:
        parsed = urlsplit(base_url)
        allowed_hosts = {
            "localhost",
            "127.0.0.1",
            "::1",
            "host.docker.internal",
            "ollama",
        }
        if (
            parsed.scheme != "http"
            or parsed.hostname not in allowed_hosts
            or parsed.username is not None
            or parsed.password is not None
            or parsed.query
            or parsed.fragment
        ):
            raise ValueError(
                "VYRO_LLM_ADVISOR_URL must be an HTTP URL for a local Ollama host"
            )
        if not model or not model.strip():
            raise ValueError("VYRO_LLM_ADVISOR_MODEL must not be empty")
        if timeout_s <= 0:
            raise ValueError("timeout_s must be positive")
        self._url = base_url.rstrip("/") + "/api/generate"
        self._model = model.strip()
        self._timeout_s = timeout_s

    def advise(self, observations: Sequence[tuple[str, int]]) -> TrafficAdvisory:
        """Classify aggregate fresh queues without exposing IDs or accepting commands."""
        if not observations:
            raise ValueError("at least one queue observation is required")
        aliases = {f"S{index}": signal_id for index, (signal_id, _) in enumerate(observations, 1)}
        if any(type(count) is not int or count < 0 for _, count in observations):
            raise ValueError("queue observations must be non-negative integers")
        model_input = [
            {"signal": alias, "queue_count": observations[index][1]}
            for index, alias in enumerate(aliases)
        ]
        allowed_signals = list(aliases)
        prompt = (
            "Classify these fresh traffic queue totals for an informational traffic "
            "dashboard. Do not control traffic. Return JSON only with exactly these "
            "fields: congestion_level (low, moderate, high, or unknown), focus_signal "
            "(one allowed signal or null), and basis (largest_queue, balanced_queues, "
            "or insufficient_data). Never return prose, phase numbers, durations, "
            "commands, or any other fields. Use only the supplied observations.\n"
            f"Allowed focus_signal values: {json.dumps(allowed_signals)}\n"
            f"Observations: {json.dumps(model_input, separators=(',', ':'))}"
        )
        request_body = json.dumps(
            {"model": self._model, "prompt": prompt, "stream": False, "format": "json"}
        ).encode("utf-8")
        request = urllib.request.Request(
            self._url,
            data=request_body,
            headers={"Content-Type": "application/json"},
            method="POST",
        )
        try:
            with urllib.request.urlopen(request, timeout=self._timeout_s) as response:
                body = response.read(65537)
            if len(body) > 65536:
                raise ValueError("Ollama response exceeds the allowed size")
            envelope = json.loads(body)
            if not isinstance(envelope, Mapping) or not isinstance(
                envelope.get("response"), str
            ):
                raise ValueError("Ollama returned an invalid response envelope")
            result = json.loads(envelope["response"])
            if not isinstance(result, Mapping):
                raise ValueError("Ollama returned an invalid advisory object")
            if set(result) != {
                "congestion_level",
                "focus_signal",
                "basis",
            }:
                raise ValueError("Ollama returned fields outside the advisory contract")
            focus_alias = result.get("focus_signal")
            if focus_alias is not None and (
                not isinstance(focus_alias, str) or focus_alias not in aliases
            ):
                raise ValueError("Ollama selected an unknown signal")
            advisory = TrafficAdvisory.model_validate(
                {
                    "model": self._model,
                    "congestion_level": result.get("congestion_level"),
                    "focus_signal_id": (
                        aliases[focus_alias] if focus_alias is not None else None
                    ),
                    "basis": result.get("basis"),
                    "observed_signal_count": len(observations),
                }
            )
            return advisory
        except (
            urllib.error.URLError,
            TimeoutError,
            OSError,
            json.JSONDecodeError,
            ValueError,
        ) as exc:
            raise AdvisorUnavailableError(
                "Local Ollama did not return a valid traffic advisory"
            ) from exc
