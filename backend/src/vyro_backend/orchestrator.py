import json
import logging
import math
import threading
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from typing import Protocol

from vyro_controller.state import Action as StateAction
from vyro_controller.state import SystemState
from vyro_controller.types import Action as ControllerAction

from .adapters import intersection_to_state
from .in_memory_state import InMemoryTrafficState
from .schemas import SignalCommand

logger = logging.getLogger(__name__)

Action = StateAction | ControllerAction


def _hold_current_phase(state: SystemState) -> StateAction:
    return StateAction(
        intersection_id=state.intersection_id,
        phase_id=state.phase_id,
        reason="hold_current_phase",
        timestamp=state.timestamp,
        schema_version=state.schema_version,
    )


class CommandPublisher(Protocol):
    def publish(
        self,
        signal_id: str,
        phase: int,
        hold_s: float,
        reason: str,
    ) -> SignalCommand: ...


class BackendOrchestrator:
    def __init__(
        self,
        traffic_state: InMemoryTrafficState,
        publisher: CommandPublisher,
        controller: Callable[[SystemState], Action | Iterable[Action]] = _hold_current_phase,
        interval_s: float = 1.0,
        max_stale_s: float = 5.0,
        hold_s: float = 15.0,
        controlled_signal_ids: Iterable[str] | None = None,
        signal_config_path: str | None = None,
        decision_logger: Callable[[dict[str, object]], object] | None = None,
        signal_configs: dict[str, SignalSafety] | None = None,
    ) -> None:
        if interval_s <= 0:
            raise ValueError("interval_s must be positive")
        if max_stale_s <= 0:
            raise ValueError("max_stale_s must be positive")
        if hold_s <= 0:
            raise ValueError("hold_s must be positive")
        self.traffic_state = traffic_state
        self.publisher = publisher
        self.controller = controller
        self.interval_s = interval_s
        self.max_stale_s = max_stale_s
        self.hold_s = hold_s
        self.controlled_signal_ids = (
            frozenset(controlled_signal_ids)
            if controlled_signal_ids is not None
            else None
        )
        self.signal_configs = (
            dict(signal_configs)
            if signal_configs is not None
            else self._load_signal_configs(signal_config_path)
        )
        self.decision_logger = decision_logger
        self._tick_lock = threading.Lock()
        self._thread_lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()

    @staticmethod
    def _load_signal_configs(path: str | None) -> dict[str, SignalSafety]:
        if path is None:
            return {}
        with open(path, encoding="utf-8") as config_file:
            document = json.load(config_file)
        if not isinstance(document, dict) or not isinstance(document.get("signals"), list):
            raise ValueError("trusted signal configuration must contain a signals array")
        configs: dict[str, SignalSafety] = {}
        for raw in document["signals"]:
            if not isinstance(raw, dict):
                raise ValueError("invalid trusted signal configuration")
            config = signal_safety_from_dict(raw)
            configs[config.signal_id] = config
        return configs

    def _pressure_per_phase(self, state: SystemState) -> dict[str, float]:
        total = sum(state.detector_counts.values())
        config = self.signal_configs.get(state.intersection_id)
        if config is None:
            return {str(state.phase_id): float(total)}
        return {
            str(phase.phase): float(total)
            for phase in config.phases
            if phase.kind == "green"
        }

    def tick(self) -> list[SignalCommand]:
        if not self._tick_lock.acquire(blocking=False):
            logger.debug("Skipped overlapping orchestrator tick")
            return []
        try:
            commands: list[SignalCommand] = []
            now = datetime.now(UTC)
            intersections = self.traffic_state.latest_intersections()
            if not intersections:
                logger.debug("No intersection state is available; skipping tick")
                return commands

            for intersection_id, intersection in sorted(intersections.items()):
                if (
                    self.controlled_signal_ids is not None
                    and intersection_id not in self.controlled_signal_ids
                ):
                    continue
                stale_s = (now - intersection.timestamp).total_seconds()
                if stale_s < 0 or stale_s > self.max_stale_s:
                    logger.warning(
                        "Skipped stale or invalid state for signal %s (age %.3fs)",
                        intersection_id,
                        stale_s,
                    )
                    continue

                state = intersection_to_state(intersection)
                action_decisions: list[dict[str, object]] = []
                try:
                    decisions = self.controller(state)
                except Exception:
                    logger.exception("Controller exception for signal %s", intersection_id)
                    continue

                if decisions is None:
                    continue
                action_items = (
                    [decisions]
                    if isinstance(decisions, (StateAction, ControllerAction))
                    else decisions
                )
                for action in action_items:
                    action_decisions.append({
                        "action": {
                            "intersection_id": getattr(action, "intersection_id", None),
                            "phase_id": getattr(action, "phase_id", None),
                            "hold_s": getattr(action, "hold_s", None),
                            "reason": getattr(action, "reason", None),
                        },
                        "safety": "pending",
                    })
                    command = self._publish_action(action, state)
                    if command is not None:
                        commands.append(command)
                    else:
                        action_decisions[-1]["safety"] = "rejected"
                if self.decision_logger is not None:
                    try:
                        self.decision_logger({
                            "signal_id": intersection_id,
                            "timestamp": now.astimezone(UTC).isoformat(),
                            "state_phase": state.phase_id,
                            "time_in_phase_s": state.time_in_phase_s,
                            "pressure_per_phase": self._pressure_per_phase(state),
                            "decisions": action_decisions,
                        })
                    except Exception:
                        logger.exception(
                            "Failed to log controller decision for %s",
                            intersection_id,
                        )
            return commands
        finally:
            self._tick_lock.release()

    def tick_once(self) -> list[SignalCommand]:
        return self.tick()

    def run_once(self) -> list[SignalCommand]:
        return self.tick()

    def _publish_action(
        self,
        action: Action,
        state: SystemState | None = None,
    ) -> SignalCommand | None:
        try:
            if isinstance(action, StateAction):
                signal_id = action.intersection_id
                phase = action.phase_id
                hold_s = getattr(action, "hold_s", self.hold_s)
            elif isinstance(action, ControllerAction):
                signal_id = action.signal_id
                phase = action.phase
                hold_s = action.hold_s
            else:
                raise TypeError("controller returned an unsupported action type")
            if (
                isinstance(phase, bool)
                or not isinstance(phase, int)
                or phase < 0
                or not isinstance(hold_s, (int, float))
                or isinstance(hold_s, bool)
                or not math.isfinite(hold_s)
                or hold_s <= 0
            ):
                logger.error(
                    "Rejected unsafe or invalid action for signal %s",
                    signal_id,
                )
                return None
            return self.publisher.publish(
                signal_id,
                phase,
                float(hold_s),
                action.reason,
            )
        except Exception:
            logger.exception(
                "Command publication failed for signal %s",
                getattr(action, "intersection_id", getattr(action, "signal_id", "unknown")),
            )
            return None

    def start(self) -> None:
        with self._thread_lock:
            if self._thread is not None and self._thread.is_alive():
                return
            self._stop_event.clear()
            self._thread = threading.Thread(
                target=self._run_loop,
                name="vyro-backend-orchestrator",
                daemon=True,
            )
            self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        with self._thread_lock:
            thread = self._thread
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=2)

    def is_running(self) -> bool:
        with self._thread_lock:
            return self._thread is not None and self._thread.is_alive()

    def _run_loop(self) -> None:
        while not self._stop_event.wait(0):
            self.tick()
            if self._stop_event.wait(self.interval_s):
                break
