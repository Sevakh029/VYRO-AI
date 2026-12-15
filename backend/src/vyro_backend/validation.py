import json
import math
import os
import threading
import time
from functools import lru_cache
from pathlib import Path
from typing import TypeAlias

from .schemas import VehicleState

YEREVAN_NETWORK_BOUNDS = {
    "min_latitude": 40.193496,
    "max_latitude": 40.216283,
    "min_longitude": 44.480780,
    "max_longitude": 44.503251,
}
MAX_REALISTIC_VEHICLE_SPEED_MPS = 83.333333333
MAX_EDGE_DISTANCE_METERS = 35.0
EdgeCoordinates: TypeAlias = tuple[tuple[float, float], ...]


@lru_cache(maxsize=1)
def _network_edges() -> dict[str, EdgeCoordinates]:
    configured_path = os.getenv("VYRO_NETWORK_GEOJSON")
    package_path = Path(__file__).with_name("yerevan_network.geojson")
    repository_path = (
        Path(__file__).resolve().parents[3]
        / "dashboard"
        / "public"
        / "yerevan_network.geojson"
    )
    network_path = (
        Path(configured_path)
        if configured_path
        else package_path
        if package_path.is_file()
        else repository_path
    )
    document = json.loads(network_path.read_text(encoding="utf-8"))
    features = document.get("features") if isinstance(document, dict) else None
    if not isinstance(features, list):
        raise ValueError(f"Network GeoJSON has no features array: {network_path}")
    edges: dict[str, EdgeCoordinates] = {}
    for feature in features:
        if not isinstance(feature, dict):
            continue
        properties = feature.get("properties")
        geometry = feature.get("geometry")
        if not isinstance(properties, dict) or not isinstance(geometry, dict):
            continue
        edge_id = properties.get("edge_id")
        coordinates = geometry.get("coordinates")
        if (
            geometry.get("type") != "LineString"
            or not isinstance(edge_id, str)
            or not isinstance(coordinates, list)
            or len(coordinates) < 2
        ):
            continue
        try:
            edges[edge_id] = tuple(
                (float(point[0]), float(point[1])) for point in coordinates
            )
        except (IndexError, TypeError, ValueError) as exc:
            raise ValueError(
                f"Network GeoJSON has invalid geometry for edge {edge_id}"
            ) from exc
    if not edges:
        raise ValueError(f"Network GeoJSON has no road geometries: {network_path}")
    return edges


def _distance_to_edge_meters(
    latitude: float,
    longitude: float,
    coordinates: EdgeCoordinates,
) -> float:
    longitude_scale = 111_320 * math.cos(math.radians(latitude))
    best_distance = math.inf
    for (x1, y1), (x2, y2) in zip(
        coordinates,
        coordinates[1:],
        strict=False,
    ):
        ax = (x1 - longitude) * longitude_scale
        ay = (y1 - latitude) * 111_320
        bx = (x2 - longitude) * longitude_scale
        by = (y2 - latitude) * 111_320
        dx = bx - ax
        dy = by - ay
        length_squared = dx * dx + dy * dy
        fraction = (
            0.0
            if length_squared == 0
            else max(0.0, min(1.0, -(ax * dx + ay * dy) / length_squared))
        )
        best_distance = min(
            best_distance,
            math.hypot(ax + fraction * dx, ay + fraction * dy),
        )
    return best_distance


def validate_vehicle_state(state: VehicleState) -> bool:
    if not math.isfinite(state.latitude) or not math.isfinite(state.longitude):
        return False
    if (
        not math.isfinite(state.speed_mps)
        or state.speed_mps < 0
        or state.speed_mps > MAX_REALISTIC_VEHICLE_SPEED_MPS
    ):
        return False
    if not -90 <= state.latitude <= 90 or not -180 <= state.longitude <= 180:
        return False
    within_bounds = (
        YEREVAN_NETWORK_BOUNDS["min_latitude"]
        <= state.latitude
        <= YEREVAN_NETWORK_BOUNDS["max_latitude"]
        and YEREVAN_NETWORK_BOUNDS["min_longitude"]
        <= state.longitude
        <= YEREVAN_NETWORK_BOUNDS["max_longitude"]
    )
    if not within_bounds:
        return False
    if state.edge_id is None:
        return True
    edge = _network_edges().get(state.edge_id)
    if edge is None:
        return False
    return (
        _distance_to_edge_meters(state.latitude, state.longitude, edge)
        <= MAX_EDGE_DISTANCE_METERS
    )


class RateLimiter:
    def __init__(
        self,
        max_messages_per_second: float = 1500.0,
        burst_capacity: float | None = None,
    ) -> None:
        if max_messages_per_second <= 0:
            raise ValueError("max_messages_per_second must be positive")
        if burst_capacity is not None and burst_capacity <= 0:
            raise ValueError("burst_capacity must be positive")
        self.max_messages_per_second = max_messages_per_second
        self._burst_capacity = burst_capacity or max_messages_per_second
        self._tokens = self._burst_capacity
        self._last_refill = time.monotonic()
        self._lock = threading.Lock()

    def allow(self) -> bool:
        now = time.monotonic()
        with self._lock:
            elapsed = max(0.0, now - self._last_refill)
            self._tokens = min(
                self._burst_capacity,
                self._tokens + elapsed * self.max_messages_per_second,
            )
            self._last_refill = now
            if self._tokens < 1:
                return False
            self._tokens -= 1
            return True
