"""Pure-Python speed-ratio congestion detection with dwell and hysteresis."""

from __future__ import annotations

import math
from dataclasses import dataclass
from datetime import UTC, datetime

DEFAULT_ACTIVATION_RATIO = 0.5
DEFAULT_RECOVERY_RATIO = 0.6
DEFAULT_PERSISTENCE_S = 10.0


@dataclass
class _ApproachState:
    congested: bool = False
    below_since: datetime | None = None
    last_updated: datetime | None = None


class CongestionDetector:
    """Track congestion independently for each approach.

    The input ratio is observed mean speed divided by the caller's free-flow
    speed. Missing observations reset a pending activation dwell but do not
    clear an active congestion state.
    """

    def __init__(
        self,
        *,
        activation_ratio: float = DEFAULT_ACTIVATION_RATIO,
        recovery_ratio: float = DEFAULT_RECOVERY_RATIO,
        persistence_s: float = DEFAULT_PERSISTENCE_S,
    ) -> None:
        for name, value in (
            ("activation_ratio", activation_ratio),
            ("recovery_ratio", recovery_ratio),
            ("persistence_s", persistence_s),
        ):
            if (
                isinstance(value, bool)
                or not isinstance(value, (int, float))
                or not math.isfinite(value)
            ):
                raise ValueError(f"{name} must be finite")
        if not 0 <= activation_ratio < recovery_ratio:
            raise ValueError("activation_ratio must be non-negative and below recovery_ratio")
        if persistence_s <= 0:
            raise ValueError("persistence_s must be positive")

        self.activation_ratio = float(activation_ratio)
        self.recovery_ratio = float(recovery_ratio)
        self.persistence_s = float(persistence_s)
        self._approaches: dict[str, _ApproachState] = {}

    def update(
        self,
        approach_id: str,
        speed_ratio: float | None,
        timestamp: datetime,
    ) -> bool:
        """Ingest one observation and return the current congestion state."""
        if not isinstance(approach_id, str) or not approach_id.strip():
            raise ValueError("approach_id must not be empty")
        approach_id = approach_id.strip()
        if not isinstance(timestamp, datetime):
            raise ValueError("timestamp must be a datetime")
        if timestamp.tzinfo is None or timestamp.utcoffset() != UTC.utcoffset(timestamp):
            raise ValueError("timestamp must be timezone-aware UTC")
        if speed_ratio is not None and (
            isinstance(speed_ratio, bool)
            or not isinstance(speed_ratio, (int, float))
            or not math.isfinite(speed_ratio)
            or speed_ratio < 0
        ):
            raise ValueError("speed_ratio must be finite and non-negative or None")

        state = self._approaches.setdefault(approach_id, _ApproachState())
        if state.last_updated is not None and timestamp < state.last_updated:
            raise ValueError("timestamp must not move backwards for an approach")
        state.last_updated = timestamp

        if speed_ratio is None:
            state.below_since = None
            return state.congested

        if speed_ratio <= self.activation_ratio:
            if not state.congested:
                if state.below_since is None:
                    state.below_since = timestamp
                elapsed_s = (timestamp - state.below_since).total_seconds()
                if elapsed_s >= self.persistence_s:
                    state.congested = True
                    state.below_since = None
        elif speed_ratio >= self.recovery_ratio:
            state.congested = False
            state.below_since = None
        else:
            state.below_since = None

        return state.congested
