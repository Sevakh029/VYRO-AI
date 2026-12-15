from datetime import UTC, datetime

from vyro_backend.schemas import VehicleState
from vyro_backend.validation import RateLimiter, validate_vehicle_state


def test_vehicle_validation_rejects_impossible_coordinates_and_speeds() -> None:
    timestamp = datetime(2026, 11, 23, tzinfo=UTC)
    off_network = VehicleState.model_construct(
        vehicle_id="vehicle-off-network",
        latitude=91,
        longitude=44.49,
        speed_mps=10,
        timestamp=timestamp,
    )
    impossible_speed = VehicleState.model_construct(
        vehicle_id="vehicle-fast",
        latitude=40.18,
        longitude=44.49,
        speed_mps=float("nan"),
        heading_deg=0,
        timestamp=timestamp,
    )

    assert not validate_vehicle_state(off_network)
    assert not validate_vehicle_state(impossible_speed)


def test_rate_limiter_rejects_load_above_limit() -> None:
    limiter = RateLimiter(max_messages_per_second=2)

    assert limiter.allow()
    assert limiter.allow()
    assert not limiter.allow()


def test_rate_limiter_refills_after_delivery_burst(monkeypatch) -> None:
    now = 0.0
    monkeypatch.setattr("vyro_backend.validation.time.monotonic", lambda: now)
    limiter = RateLimiter(max_messages_per_second=2, burst_capacity=4)

    assert limiter.allow()
    assert limiter.allow()
    assert limiter.allow()
    assert limiter.allow()
    assert not limiter.allow()

    now = 0.5
    assert limiter.allow()
    assert not limiter.allow()


def test_vehicle_validation_rejects_realistic_speed_limit_breach() -> None:
    timestamp = datetime(2026, 11, 23, tzinfo=UTC)
    too_fast = VehicleState.model_construct(
        vehicle_id="vehicle-too-fast",
        latitude=40.20,
        longitude=44.49,
        speed_mps=84,
        timestamp=timestamp,
    )

    assert not validate_vehicle_state(too_fast)


def test_vehicle_validation_accepts_only_yerevan_network_bounds() -> None:
    timestamp = datetime(2026, 11, 23, tzinfo=UTC)
    inside = VehicleState.model_construct(
        vehicle_id="vehicle-inside",
        latitude=40.20,
        longitude=44.49,
        speed_mps=10,
        timestamp=timestamp,
    )
    outside = VehicleState.model_construct(
        vehicle_id="vehicle-outside",
        latitude=40.30,
        longitude=44.49,
        speed_mps=10,
        timestamp=timestamp,
    )

    assert validate_vehicle_state(inside)
    assert not validate_vehicle_state(outside)


def test_vehicle_edge_observation_must_match_network_geometry() -> None:
    timestamp = datetime(2026, 11, 23, tzinfo=UTC)
    on_edge = VehicleState.model_construct(
        vehicle_id="vehicle-on-edge",
        latitude=40.202426954240316,
        longitude=44.49392047037026,
        speed_mps=10,
        heading_deg=0,
        timestamp=timestamp,
        edge_id="-1123828976#0",
    )
    off_edge_inside_bounds = VehicleState.model_construct(
        vehicle_id="vehicle-off-edge",
        latitude=40.2,
        longitude=44.49,
        speed_mps=10,
        heading_deg=0,
        timestamp=timestamp,
        edge_id="-1123828976#0",
    )

    assert validate_vehicle_state(on_edge)
    assert not validate_vehicle_state(off_edge_inside_bounds)


def test_vehicle_validation_rejects_unknown_network_edge_id() -> None:
    state = VehicleState.model_construct(
        vehicle_id="vehicle-unknown-edge",
        latitude=40.205,
        longitude=44.495,
        speed_mps=10,
        heading_deg=0,
        timestamp=datetime(2026, 11, 23, tzinfo=UTC),
        edge_id="not-a-network-edge",
    )

    assert not validate_vehicle_state(state)
