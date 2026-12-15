import pytest

from scripts.load_test_mqtt import (
    backend_acceptance_passed,
    backend_drain_completed,
    load_mqtt_credentials,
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


def test_load_acceptance_rejects_submission_failures_and_validation_drops() -> None:
    complete = {
        "drain_completed": True,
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
