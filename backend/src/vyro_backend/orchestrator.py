import json
import logging
import math
import threading
from collections.abc import Callable, Iterable
from datetime import UTC, datetime
from typing import Any, Protocol

from vyro_controller.command_guard import validate_command
from vyro_controller.decide import decide
from vyro_controller.estimator import estimate_state
from vyro_controller.pressure import PhaseWaitTracker
from vyro_controller.safety import SignalSafety, signal_safety_from_dict
from vyro_controller.state import Action as StateAction
from vyro_controller.state import SystemState
from vyro_controller.sumo_config import adapt_sumo_signal_records
from vyro_controller.timing_model import DecisionTreeQueueModel
from vyro_controller.types import Action as ControllerAction
from vyro_controller.types import SignalConfig, parse_signals_config

from .adapters import intersection_to_state
from .in_memory_state import InMemoryTrafficState
from .schemas import IntersectionState, SignalCommand

logger = logging.getLogger(__name__)

Action = StateAction | ControllerAction


def _legacy_signal_safety_config(raw: dict[str, object]) -> dict[str, object]:
    signal_id = raw.get("signal_id")
    raw_phases = raw.get("phases")
    if not isinstance(signal_id, str) or not isinstance(raw_phases, list):
        raise ValueError("invalid legacy signal safety configuration")

    phases: list[dict[str, object]] = []
    yellow_phase: int | None = None
    all_red_phase: int | None = None
    for item in raw_phases:
        if not isinstance(item, dict):
            raise ValueError(f"signal {signal_id} has an invalid phase")
        phase = item.get("index")
        duration = item.get("duration_s")
        state = item.get("state")
        if (
            isinstance(phase, bool)
            or not isinstance(phase, int)
            or isinstance(duration, bool)
            or not isinstance(duration, (int, float))
            or not math.isfinite(duration)
            or duration <= 0
            or not isinstance(state, str)
        ):
            raise ValueError(f"signal {signal_id} has invalid phase data")
        if "G" in state or "g" in state:
            kind = "green"
        elif "y" in state or "Y" in state:
            kind = "yellow"
            yellow_phase = phase
        elif "r" in state or "R" in state:
            kind = "all_red"
            all_red_phase = phase
        else:
            raise ValueError(f"signal {signal_id} phase {phase} has unknown state")
        phases.append({
            "phase": phase,
            "kind": kind,
            "minimum_green_s": float(duration) if kind != "yellow" else 0.0,
            "yellow_s": float(duration) if kind == "yellow" else 0.0,
            "all_red_s": float(duration) if kind == "all_red" else 0.0,
            "detectors": (
                list(raw.get("approaches", []))
                if kind == "green" and isinstance(raw.get("approaches"), list)
                else []
            ),
        })

    if yellow_phase is None or all_red_phase is None:
        raise ValueError(f"signal {signal_id} must define yellow and all-red phases")
    return {
        "signal_id": signal_id,
        "phases": phases,
        "yellow_phase": yellow_phase,
        "all_red_phase": all_red_phase,
        "max_wait_s": raw.get("max_wait_s", 120.0),
        "max_green_s": raw.get("max_green_s", 120.0),
    }


def _hold_current_phase(state: SystemState) -> StateAction:
    return StateAction(
        intersection_id=state.intersection_id,
        phase_id=state.phase_id,
        reason="hold_current_phase",
        timestamp=state.timestamp,
        schema_version=state.schema_version,
    )


def _pressure_configs_from_safety(
    signal_configs: dict[str, SignalSafety],
) -> dict[str, Any]:
    signals: dict[str, Any] = {}
    for signal_id, config in signal_configs.items():
        phases: dict[str, object] = {}
        for phase in config.phases:
            if phase.allowed_next is not None:
                allowed_next = list(phase.allowed_next)
            elif phase.kind == "green":
                allowed_next = [config.yellow_phase]
            elif phase.kind == "yellow":
                allowed_next = [config.all_red_phase]
            else:
                allowed_next = [
                    item.phase for item in config.phases if item.kind == "green"
                ]
            phases[str(phase.phase)] = {
                "kind": phase.kind,
                "min_green_s": (
                    phase.minimum_green_s
                    if phase.kind == "green"
                    else phase.yellow_s
                    if phase.kind == "yellow"
                    else phase.all_red_s
                ),
                "yellow_s": phase.yellow_s,
                "all_red_s": phase.all_red_s,
                "detectors": list(phase.detector_ids),
                "allowed_next": allowed_next,
                "max_wait_s": config.max_wait_s,
                "max_green_s": config.max_green_s,
            }
        signals[signal_id] = {"phases": phases}
    return {"signals": signals}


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
        decision_callback: Callable[[dict[str, object]], object] | None = None,
        signal_configs: dict[str, SignalSafety] | None = None,
        timing_model: DecisionTreeQueueModel | None = None,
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
        if signal_configs is not None:
            self.signal_configs = dict(signal_configs)
            pressure_configs = parse_signals_config(
                _pressure_configs_from_safety(self.signal_configs)
            )
        else:
            self.signal_configs, pressure_configs = self._load_signal_configs(
                signal_config_path
            )
        if controller is _hold_current_phase and self.signal_configs:
            if timing_model is None:
                self.controller = lambda state: decide(state, pressure_configs)
            else:
                self.controller = lambda state: decide(
                    state,
                    pressure_configs,
                    timing_model=timing_model,
                )
        self.pressure_configs: dict[str, SignalConfig] = pressure_configs
        self.phase_wait_tracker = PhaseWaitTracker(
            max_elapsed_s=max(interval_s * 2, 1.0)
        )
        self.decision_logger = decision_logger
        self.decision_callback = decision_callback
        self._tick_lock = threading.Lock()
        self._thread_lock = threading.Lock()
        self._thread: threading.Thread | None = None
        self._stop_event = threading.Event()

    @staticmethod
    def _load_signal_configs(
        path: str | None,
    ) -> tuple[dict[str, SignalSafety], dict[str, SignalConfig]]:
        if path is None:
            return {}, {}
        with open(path, encoding="utf-8") as config_file:
            document = json.load(config_file)
        if isinstance(document, dict):
            entries = document.get("signals")
        else:
            entries = document
        if not isinstance(entries, list):
            raise ValueError("trusted signal configuration must contain a signals array")
        if all(
            isinstance(raw, dict)
            and isinstance(raw.get("phases"), list)
            and all(
                isinstance(phase, dict)
                and "state" in phase
                and ("index" in phase or "phase" in phase)
                for phase in raw["phases"]
            )
            for raw in entries
        ):
            controller_configs, safety_configs = adapt_sumo_signal_records(entries)
            return safety_configs, controller_configs
        configs: dict[str, SignalSafety] = {}
        for raw in entries:
            if not isinstance(raw, dict):
                raise ValueError("invalid trusted signal configuration")
            if "yellow_phase" not in raw and isinstance(raw.get("phases"), list):
                raw = _legacy_signal_safety_config(raw)
            config = signal_safety_from_dict(raw)
            configs[config.signal_id] = config
        return configs, parse_signals_config(_pressure_configs_from_safety(configs))

    def _pressure_per_phase(self, state: SystemState) -> dict[str, float]:
        config = self.signal_configs.get(state.intersection_id)
        if config is None:
            return {str(state.phase_id): float(sum(state.detector_counts.values()))}
        return {
            str(phase.phase): float(
                sum(
                    state.detector_counts.get(detector_id, 0)
                    for detector_id in phase.detector_ids
                )
                if phase.detector_ids
                else sum(state.detector_counts.values())
            )
            for phase in config.phases
            if phase.kind == "green"
        }

    def tick(
        self, *, observations: dict[str, IntersectionState] | None = None
    ) -> list[SignalCommand]:
        if not self._tick_lock.acquire(blocking=False):
            logger.debug("Skipped overlapping orchestrator tick")
            return []
        try:
            commands: list[SignalCommand] = []
            now = datetime.now(UTC)
            intersections = (
                self.traffic_state.latest_intersections() if observations is None else observations
            )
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

                state = estimate_state(intersection_to_state(intersection))
                pressure_config = self.pressure_configs.get(intersection_id)
                if pressure_config is not None:
                    state = self.phase_wait_tracker.update(state, pressure_config)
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
                    typed = isinstance(action, ControllerAction)
                    action_decisions.append({
                        "action": {
                            "intersection_id": (
                                action.signal_id if typed
                                else getattr(action, "intersection_id", None)
                            ),
                            "phase_id": (
                                action.phase if typed else getattr(action, "phase_id", None)
                            ),
                            "hold_s": getattr(action, "hold_s", self.hold_s),
                            "reason": getattr(action, "reason", None),
                        },
                        "safety": "pending",
                    })
                    command = self._publish_action(action, state)
                    if command is not None:
                        action_decisions[-1]["safety"] = "accepted"
                        commands.append(command)
                    else:
                        action_decisions[-1]["safety"] = "rejected"
                decision_record: dict[str, object] = {
                    "signal_id": intersection_id,
                    "timestamp": (
                        now.astimezone(UTC).isoformat().replace("+00:00", "Z")
                    ),
                    "state_phase": state.phase_id,
                    "time_in_phase_s": state.time_in_phase_s,
                    "phase_wait_s": state.phase_wait_s,
                    "pressure_per_phase": self._pressure_per_phase(state),
                    "decisions": action_decisions,
                }
                if self.decision_logger is not None:
                    try:
                        self.decision_logger(decision_record)
                    except Exception:
                        logger.exception(
                            "Failed to log controller decision for %s",
                            intersection_id,
                        )
                if self.decision_callback is not None:
                    try:
                        self.decision_callback(decision_record)
                    except Exception:
                        logger.exception(
                            "Failed to broadcast controller decision for %s",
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
                state_action = action
            elif isinstance(action, ControllerAction):
                signal_id = action.signal_id
                phase = action.phase
                hold_s = action.hold_s
                state_action = StateAction(
                    intersection_id=signal_id,
                    phase_id=phase,
                    reason=action.reason,
                    timestamp=state.timestamp if state is not None else datetime.now(UTC),
                    hold_s=hold_s,
                )
            else:
                raise TypeError("controller returned an unsupported action type")
            config = self.signal_configs.get(signal_id)
            if config is None:
                logger.error(
                    "Rejected action because signal %s has no trusted safety config",
                    signal_id,
                )
                return None
            if state is None:
                state = SystemState(
                    intersection_id=signal_id,
                    phase_id=phase,
                    time_in_phase_s=0.0,
                    detector_counts={},
                    timestamp=state_action.timestamp,
                )
            decision = validate_command(state_action, state, config)
            if not decision.accepted:
                logger.error(
                    "Rejected unsafe action for signal %s: %s",
                    signal_id,
                    decision.reason,
                )
                return None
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
        self.traffic_state.wake_controller()
        with self._thread_lock:
            thread = self._thread
        if thread is not None and thread.is_alive() and thread is not threading.current_thread():
            thread.join(timeout=2)

    def is_running(self) -> bool:
        with self._thread_lock:
            return self._thread is not None and self._thread.is_alive()

    def _run_loop(self) -> None:
        previous: dict[str, datetime] = {}
        while not self._stop_event.is_set():
            observations = self.traffic_state.next_observations(
                previous, self.controlled_signal_ids, self._stop_event, self.interval_s
            )
            if observations and not self._stop_event.is_set():
                self.tick(observations=observations)
                previous.update({key: item.timestamp for key, item in observations.items()})
