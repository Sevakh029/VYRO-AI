from typing import Protocol

from .schemas import VehicleAdvisory, VehicleState

ADVISORY_TOPIC = "vyro/v1/vehicle/advisory"


class CongestionAdvisoryAgent:
    """Notify each observed vehicle on entry to a congested approach."""

    def __init__(self) -> None:
        self._sent: dict[str, str] = {}

    def pending(
        self, vehicles: list[VehicleState], congested: set[str],
    ) -> list[VehicleAdvisory]:
        active = {v.vehicle_id: v for v in vehicles if v.edge_id in congested}
        self._sent = {
            key: edge for key, edge in self._sent.items()
            if key in active and active[key].edge_id == edge
        }
        return [
            VehicleAdvisory(
                vehicle_id=key, advisory_type="congestion",
                message=f"Slow traffic observed on approach {vehicle.edge_id}",
                timestamp=vehicle.timestamp,
            )
            for key, vehicle in active.items() if key not in self._sent
        ]

    def sent(self, vehicle_id: str, edge: str) -> None:
        self._sent[vehicle_id] = edge


class AdvisoryMQTTPublisher(Protocol):
    def publish(
        self,
        topic: str,
        payload: str,
        qos: int,
    ) -> object: ...


def advisory_topic(vehicle_id: str) -> str:
    if not vehicle_id:
        raise ValueError("vehicle_id must not be empty")
    del vehicle_id
    return ADVISORY_TOPIC


class AdvisoryPublisher:
    def __init__(self, publisher: AdvisoryMQTTPublisher) -> None:
        self.publisher = publisher

    def publish(self, advisory: VehicleAdvisory) -> object:
        return self.publisher.publish(
            advisory_topic(advisory.vehicle_id),
            advisory.model_dump_json(by_alias=True),
            qos=1,
        )
