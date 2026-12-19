from collections import OrderedDict
from datetime import datetime
from threading import Condition, Event, Lock

from pydantic import BaseModel

from .schemas import IntersectionState, SignalCommand, VehicleState


class ScenarioState(BaseModel):
    name: str = "normal"
    status: str = "stopped"
    policy: str = "fixed"


class InMemoryTrafficState:
    def __init__(self, *, max_vehicles: int = 10000) -> None:
        if max_vehicles <= 0:
            raise ValueError("max_vehicles must be positive")
        self._max_vehicles = max_vehicles
        self._lock = Lock()
        self._changed = Condition(self._lock)
        self._vehicles: OrderedDict[str, VehicleState] = OrderedDict()
        self._intersections: dict[str, IntersectionState] = {}
        self._commands: dict[str, SignalCommand] = {}
        self._scenario = ScenarioState()

    def receive_vehicle(self, message: VehicleState) -> None:
        with self._lock:
            current = self._vehicles.get(message.vehicle_id)
            if current is not None and current.timestamp >= message.timestamp:
                return
            self._vehicles[message.vehicle_id] = message
            self._vehicles.move_to_end(message.vehicle_id)
            if len(self._vehicles) > self._max_vehicles:
                self._vehicles.popitem(last=False)

    def receive_intersection(self, message: IntersectionState) -> None:
        with self._changed:
            current = self._intersections.get(message.intersection_id)
            if current is not None and current.timestamp >= message.timestamp:
                return
            self._intersections[message.intersection_id] = message
            self._changed.notify_all()

    def wake_controller(self) -> None:
        with self._changed:
            self._changed.notify_all()

    def next_observations(
        self,
        previous: dict[str, datetime],
        signals: frozenset[str] | None,
        stop: Event,
        timeout: float,
    ) -> dict[str, IntersectionState]:
        """Wake on a fresh batch. On timeout return only updated signals."""
        def fresh(key: str) -> bool:
            return key in self._intersections and (
                key not in previous or self._intersections[key].timestamp > previous[key]
            )

        def ready() -> bool:
            targets = signals if signals is not None else self._intersections.keys()
            return stop.is_set() or (bool(targets) and all(fresh(key) for key in targets))

        with self._changed:
            self._changed.wait_for(ready, timeout)
            if stop.is_set():
                return {}
            return {
                key: state for key, state in self._intersections.items()
                if (signals is None or key in signals) and fresh(key)
            }

    def receive_command(self, message: SignalCommand) -> None:
        with self._lock:
            self._commands[message.signal_id] = message

    def set_scenario(self, name: str, status: str, policy: str = "fixed") -> None:
        with self._lock:
            self._scenario = ScenarioState(name=name, status=status, policy=policy)

    def latest_intersections(self) -> dict[str, IntersectionState]:
        with self._lock:
            return dict(self._intersections)

    def reset(self) -> None:
        with self._lock:
            self._vehicles.clear()
            self._intersections.clear()
            self._commands.clear()
            self._scenario = ScenarioState()

    def snapshot(self) -> dict[str, object]:
        with self._lock:
            return {
                "vehicles": {
                    key: value.model_dump(mode="json", by_alias=True)
                    for key, value in self._vehicles.items()
                },
                "intersections": {
                    key: value.model_dump(mode="json", by_alias=True)
                    for key, value in self._intersections.items()
                },
                "commands": {
                    key: value.model_dump(mode="json", by_alias=True)
                    for key, value in self._commands.items()
                },
                "scenario": self._scenario.model_dump(mode="json"),
            }
