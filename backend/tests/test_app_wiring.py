import asyncio


def test_acknowledgments_are_persisted_by_the_application_bus() -> None:
    from vyro_backend.app import acknowledgement_bus, sqlite_message_logger

    assert acknowledgement_bus.ack_logger == sqlite_message_logger.log_acknowledgement_async


def test_command_status_metrics_endpoint_is_registered() -> None:
    from vyro_backend.app import app, command_status_metrics

    metrics = asyncio.run(command_status_metrics())
    assert any(route.path == "/metrics/command-status" for route in app.routes)
    assert set(metrics) == {
        "pending_count",
        "fallback_count",
        "orchestrator_running",
    }
