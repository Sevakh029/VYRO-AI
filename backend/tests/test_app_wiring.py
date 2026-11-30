def test_acknowledgments_are_persisted_by_the_application_bus() -> None:
    from vyro_backend.app import acknowledgement_bus, sqlite_message_logger

    assert acknowledgement_bus.ack_logger == sqlite_message_logger.log_acknowledgement_async
