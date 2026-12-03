"""Shared SUMO phase timing helpers for live and headless control paths."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any


def elapsed_phase_seconds(
    traci_api: Any,
    signal_id: str,
) -> float:
    """Read elapsed time from TraCI/libsumo using the same public API."""
    get_spent_duration: Callable[[str], float] = (
        traci_api.trafficlight.getSpentDuration
    )
    elapsed = float(get_spent_duration(signal_id))
    if elapsed < 0:
        raise ValueError(f"negative phase elapsed time for signal {signal_id}: {elapsed}")
    return elapsed
