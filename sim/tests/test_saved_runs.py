"""Negative controls for offline Docker evidence reconciliation."""

import pytest

from scripts.check_saved_runs import bridge, check_load, diagnose_window


@pytest.fixture
def workload():
    data = {
        "run_id": "example",
        "publisher_scheduled_messages": 93000,
        "publisher_skipped_messages": 300,
        "publisher_skipped_by_reason": {
            "expired_batch": 20,
            "window_ended": 30,
            "inflight_limit": 250,
        },
        "requested_rate_msg_s": 1550,
        "publisher_window_duration_s": 60,
        "measurement_duration_s": 60,
        "publisher_max_inflight_during_window": 1024,
        "publisher_max_inflight_limit": 1024,
        "backend_accepted_during_measurement": 92700,
        "backend_accepted_rate_during_measurement_msg_s": 1545,
        "backend_accepted_rate_target_msg_s": 1500,
        "backend_accepted_rate_target_met": True,
        "backend_acceptance_passed": True,
        "backend_drain_completed": True,
        "no_unexpected_service_restarts": True,
        "persistence_drain_error": None,
        "sqlite_write_metrics": {"write_failures": 0, "queue_depth": 0},
        "post_load_recovery": {
            "accepted_persisted": True,
            "database_counts": {"accepted": 10, "persisted": 10, "rejected": 0},
            "messages_sent": 10,
        },
        "raw_sample_count": 1,
        "monitoring_errors": [],
        "loss": {
            "publisher_to_broker": 0,
            "backend_to_sqlite": 0,
            "broker_drop_counter_delta": 0,
            "broker_to_backend": 0,
            "broker_to_backend_unaccounted_after_drop_counter": 0,
            "broker_to_observer": 0,
        },
        "backend_rejected_during_measurement": 0,
        "backend_received_during_measurement": 92700,
    }
    for field in (
        "publisher_submit_attempts",
        "publisher_requested_messages",
        "publisher_queued_messages",
        "publisher_puback_messages",
        "broker_delivered_run_messages",
        "backend_received_messages_delta",
        "backend_accepted_messages_delta",
        "sqlite_persisted_run_messages",
        "sqlite_accepted_run_messages",
    ):
        data[field] = 92700
    for field in (
        "publisher_failure_count",
        "publisher_missing_puback_count",
        "publisher_submission_failure_count",
        "backend_rejected_messages_delta",
        "sqlite_rejected_run_messages",
        "broker_publish_messages_dropped_delta",
        "backend_queue_depth_after_drain",
    ):
        data[field] = 0
    return data, [
        {
            "elapsed_s": 5,
            "ingestion": {"accepted": 7700, "rejected": 0},
            "persistence": {"write_failures": 0},
            "broker_system": {"$SYS/broker/publish/messages/dropped": 0},
        }
    ]


def test_skips_and_loss_are_distinct(workload):
    report = check_load(*workload)
    assert report["passed"] and report["skipped"] == 300
    assert report["submitted"] == report["persisted"] == 92700
    assert diagnose_window(*workload)["limiting_stage"] == "target_met"


def test_diagnosis_retains_failure_and_distinguishes_late_drain(workload):
    data, samples = workload
    data.update(
        backend_acceptance_passed=False,
        backend_accepted_rate_target_met=False,
        backend_received_during_measurement=89400,
        backend_accepted_during_measurement=89400,
        backend_accepted_rate_during_measurement_msg_s=1490,
    )
    result = diagnose_window(data, samples)
    assert result["limiting_stage"] == "accepted_too_late"
    assert result["accepted_after_window"] == 3300
    assert not result["passed"]
    with pytest.raises(ValueError, match="throughput gate"):
        check_load(data, samples)
    for field, value in data.items():
        if value == 92700:
            data[field] = 89400
    data["publisher_skipped_messages"] = 3600
    del data["publisher_skipped_by_reason"]
    result = diagnose_window(data, samples)
    assert result["limiting_stage"] == "insufficient_submissions"
    assert result["skip_reasons"] is None
    assert result["accepted_after_window"] == 0
    assert not result["passed"]
    data["sqlite_persisted_run_messages"] -= 1
    with pytest.raises(ValueError, match="sqlite_persisted"):
        diagnose_window(data, samples)


@pytest.mark.parametrize(
    "key,value",
    [
        ("loss", {}),
        ("backend_rejected_during_measurement", 1),
        ("measurement_duration_precise_s", 60.5),
        ("publisher_skipped_messages", 301),
        ("backend_accepted_during_measurement", 89400),
        ("sqlite_persisted_run_messages", 92699),
        ("broker_publish_messages_dropped_delta", 1),
        ("backend_accepted_rate_target_msg_s", 1300),
        ("raw_sample_count", 2),
        ("backend_rejected_messages_delta", 1),
        ("publisher_skipped_by_reason", {}),
        ("publisher_max_inflight_during_window", 1023),
        ("publisher_skipped_by_reason", {
            "expired_batch": True, "window_ended": 49, "inflight_limit": 250,
        }),
    ],
)
def test_false_positive_summaries_are_rejected(workload, key, value):
    workload[0][key] = value
    with pytest.raises(ValueError):
        check_load(*workload)


def test_raw_failure_overrides_header(workload):
    workload[1][0]["persistence"]["write_failures"] = 1
    with pytest.raises(ValueError, match="raw sample"):
        check_load(*workload)


def test_bridge_requires_every_tick_and_unique_applied_commands(tmp_path):
    log = tmp_path / "bridge.log"
    event = "bridge_command command_id=abc signal_id=one applied=True\n"
    tick = "bridge_tick sim_time=1.000 mqtt_publish_failures=0\n"
    log.write_text(tick + event)
    assert bridge(log, 1, {"one"}) == {"abc": "one"}
    for text in (event, tick + event * 2, tick + event.replace("True", "False")):
        log.write_text(text)
        with pytest.raises(ValueError):
            bridge(log, 1, {"one"})
