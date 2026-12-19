import pytest

from scripts.load_test_mqtt import (
    backend_acceptance_passed,
    backend_drain_completed,
    command_completion_summary,
    command_latency_delta,
    container_restarts_unchanged,
    load_mqtt_credentials,
    paced_batches,
)


def test_backend_drain_uses_actual_broker_delivery_count() -> None:
    assert backend_drain_completed(
        expected_messages=50_012,
        broker_delivered=50_012,
        backend_received=50_012,
        sqlite_persisted=50_012,
        queue_depth=0,
        stable_empty_queue_samples=3,
    )
    assert not backend_drain_completed(
        expected_messages=50_013,
        broker_delivered=50_012,
        backend_received=50_012,
        sqlite_persisted=50_012,
        queue_depth=0,
        stable_empty_queue_samples=3,
    )


def test_load_acceptance_rejects_submission_failures_and_unaccounted_messages() -> None:
    complete = {
        "drain_completed": True,
        "backend_accepted_rate_msg_s": 1500,
        "requested": 5,
        "queued": 5,
        "pubacks": 5,
        "broker_delivered": 5,
        "backend_received": 5,
        "backend_accepted": 5,
        "backend_rejected": 0,
        "sqlite_persisted": 5,
        "sqlite_accepted": 5,
        "sqlite_rejected": 0,
        "publish_failures": 0,
    }

    assert backend_acceptance_passed(**complete)
    assert not backend_acceptance_passed(**{**complete, "requested": 10})
    assert not backend_acceptance_passed(**{**complete, "backend_rejected": 1})
    assert not backend_acceptance_passed(
        **{**complete, "backend_accepted_rate_msg_s": 1499.99}
    )


def test_load_acceptance_allows_only_persisted_rate_limited_rejections() -> None:
    accounted_rejections = {
        "drain_completed": True,
        "backend_accepted_rate_msg_s": 1500,
        "requested": 5,
        "queued": 5,
        "pubacks": 5,
        "broker_delivered": 5,
        "backend_received": 5,
        "backend_accepted": 4,
        "backend_rejected": 1,
        "sqlite_persisted": 5,
        "sqlite_accepted": 4,
        "sqlite_rejected": 1,
        "publish_failures": 0,
        "all_rejections_rate_limited": True,
    }

    assert backend_acceptance_passed(**accounted_rejections)
    assert not backend_acceptance_passed(
        **{**accounted_rejections, "all_rejections_rate_limited": False}
    )


def test_container_restart_check_requires_running_healthy_stable_services() -> None:
    before = {
        "vyro-backend": {
            "status": "running",
            "restart_count": 0,
            "health": "healthy",
        },
        "vyro-mosquitto": {
            "status": "running",
            "restart_count": 0,
            "health": "healthy",
        },
    }

    assert container_restarts_unchanged(before, before)
    assert not container_restarts_unchanged(
        before,
        {
            **before,
            "vyro-backend": {**before["vyro-backend"], "restart_count": 1},
        },
    )
    assert not container_restarts_unchanged(
        before,
        {
            **before,
            "vyro-mosquitto": {**before["vyro-mosquitto"], "health": "unhealthy"},
        },
    )


def test_command_latency_delta_reports_only_new_histogram_samples() -> None:
    before = {
        "count": 5,
        "mean_ms": 100.0,
        "buckets": {"0-100ms": 2, "100-200ms": 3},
    }
    after = {
        "count": 8,
        "mean_ms": 125.0,
        "buckets": {"0-100ms": 3, "100-200ms": 4, "200-300ms": 1},
    }

    assert command_latency_delta(before, after) == {
        "count": 3,
        "mean_ms": pytest.approx(500 / 3),
        "buckets": {"0-100ms": 1, "100-200ms": 1, "200-300ms": 1},
    }


def test_command_latency_delta_rejects_counter_reset() -> None:
    with pytest.raises(RuntimeError, match="counter decreased"):
        command_latency_delta(
            {"count": 2, "mean_ms": 100, "buckets": {"0-100ms": 2}},
            {"count": 1, "mean_ms": 100, "buckets": {"0-100ms": 1}},
        )


def test_command_completion_summary_distinguishes_applied_and_rejected_acks() -> None:
    summary = command_completion_summary(
        {
            "published_commands": 10,
            "received_acks": 9,
            "statuses": {
                "applied": 7,
                "delayed_applied": 1,
                "rejected": 1,
                "timeout": 1,
            },
        }
    )

    assert summary["applied_acknowledgements"] == 8
    assert summary["rejected_acknowledgements"] == 1
    assert summary["timeouts"] == 1
    assert summary["applied_ack_completion_rate"] == 0.8


def test_load_mqtt_credentials_reads_project_env_without_overriding_environment(
    tmp_path,
    monkeypatch,
) -> None:
    env_file = tmp_path / ".env"
    env_file.write_text(
        "MQTT_USERNAME=file-user\nMQTT_PASSWORD='file-password'\n",
        encoding="utf-8",
    )
    monkeypatch.setattr("scripts.load_test_mqtt.ROOT", tmp_path)
    monkeypatch.setenv("MQTT_USERNAME", "environment-user")
    monkeypatch.delenv("MQTT_PASSWORD", raising=False)

    assert load_mqtt_credentials() == ("environment-user", "file-password")


def test_load_mqtt_credentials_fails_when_not_configured(
    tmp_path,
    monkeypatch,
) -> None:
    monkeypatch.setattr("scripts.load_test_mqtt.ROOT", tmp_path)
    monkeypatch.delenv("MQTT_USERNAME", raising=False)
    monkeypatch.delenv("MQTT_PASSWORD", raising=False)

    with pytest.raises(RuntimeError, match="MQTT_USERNAME and MQTT_PASSWORD"):
        load_mqtt_credentials()


def test_paced_batches_preserve_target_message_count() -> None:
    now = 0.0

    def clock():
        return now

    def sleep(seconds):
        nonlocal now
        now += seconds

    batches = list(
        paced_batches(1550, 60, 0, clock=clock, sleep=sleep)
    )

    assert len(batches) == 3000
    assert sum(count for count, _ in batches) == 93000
    assert all(count == 31 and available for count, available in batches)


def test_paced_batches_skip_missed_slots_without_catching_up() -> None:
    now = 0.0
    first = True

    def clock():
        return now

    def sleep(seconds):
        nonlocal now, first
        now += seconds
        if first:
            now += 0.045
            first = False

    batches = list(
        paced_batches(1550, 0.08, 0, clock=clock, sleep=sleep)
    )

    assert batches == [
        (31, False),
        (31, False),
        (31, True),
        (31, True),
    ]


def test_paced_batches_support_fractional_batch_sizes() -> None:
    now = 0.0

    def clock():
        return now

    def sleep(seconds):
        nonlocal now
        now += seconds

    batches = list(
        paced_batches(1525, 0.04, 0, clock=clock, sleep=sleep)
    )

    assert batches == [(30, True), (31, True)]


def test_prepared_publications_are_identical_to_the_full_workload():
    import json

    from scripts.load_test_mqtt import load_templates

    templates = load_templates("load-demo")
    assert len(templates) == 200
    for i, (prefix, suffix) in enumerate(templates):
        timestamp = f"2026-12-18T12:00:00.{i:06d}Z"
        assert prefix + timestamp.encode("ascii") + suffix == json.dumps({
            "vehicle_id": f"load-demo-{i:03d}", "latitude": 40.205, "longitude": 44.492,
            "speed_mps": 5.0, "heading_deg": 0.0, "timestamp": timestamp, "schema_version":"0.2"
        }).encode("ascii")
