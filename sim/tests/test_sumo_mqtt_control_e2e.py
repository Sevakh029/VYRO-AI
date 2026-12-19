import os
import time
import uuid
from pathlib import Path

import paho.mqtt.client as mqtt
import pytest
from paho.mqtt.enums import CallbackAPIVersion
from vyro_backend.command_bus import (
    AcknowledgementHandler,
    CommandBus,
    MQTTCommandPublisher,
)
from vyro_backend.mqtt_subscriber import MQTTSubscriber

from sim.sumo_mqtt_bridge import NetworkProjection, SumoMqttBridge


def test_live_sumo_mqtt_command_ack_round_trip(tmp_path: Path) -> None:
    if os.getenv("VYRO_RUN_MQTT_E2E") != "1":
        pytest.skip("set VYRO_RUN_MQTT_E2E=1 to run against SUMO and a live broker")

    sumo_home = os.getenv("SUMO_HOME")
    if not sumo_home:
        pytest.fail("SUMO_HOME is required for the live MQTT integration test")
    try:
        import sumolib
        import traci
    except ImportError as exc:
        pytest.fail(f"SUMO Python tools are required for the live test: {exc}")

    username = os.getenv("MQTT_USERNAME")
    password = os.getenv("MQTT_PASSWORD")
    if bool(username) != bool(password):
        pytest.fail("MQTT_USERNAME and MQTT_PASSWORD must be set together")

    root = Path(__file__).resolve().parents[2]
    network_file = root / "sim" / "net" / "yerevan_v0.net.xml"
    routes_file = tmp_path / "empty.rou.xml"
    routes_file.write_text("<routes />\n", encoding="utf-8")
    signal_id = os.getenv("VYRO_MQTT_E2E_SIGNAL", "11144080253")
    host = os.getenv("MQTT_HOST", "127.0.0.1")
    port = int(os.getenv("MQTT_PORT", "1883"))
    network = sumolib.net.readNet(str(network_file))

    ack_handler: AcknowledgementHandler | None = None

    def receive_ack(
        topic: str,
        payload: bytes,
        retained: bool = False,
    ) -> bool:
        if retained:
            return False
        if ack_handler is None:
            return False
        return ack_handler.receive(topic, payload)

    subscriber = MQTTSubscriber(
        host=host,
        port=port,
        on_message=receive_ack,
        username=username,
        password=password,
    )
    bus = CommandBus(MQTTCommandPublisher(subscriber.client), timeout_s=10)
    ack_handler = AcknowledgementHandler(bus)
    bridge_client = mqtt.Client(
        CallbackAPIVersion.VERSION2,
        client_id=f"vyro-sumo-e2e-{uuid.uuid4()}",
    )
    bridge = SumoMqttBridge(
        NetworkProjection(network.convertXY2LonLat),
        bridge_client,
    )
    bridge_client.on_connect = bridge.on_connect
    bridge_client.on_disconnect = bridge.on_disconnect
    bridge_client.on_message = bridge.on_message
    if username is not None:
        bridge_client.username_pw_set(username, password)

    traci_started = False
    bridge_loop_started = False
    try:
        subscriber.start()
        deadline = time.monotonic() + 10
        while not subscriber.connected and time.monotonic() < deadline:
            time.sleep(0.02)
        assert subscriber.connected, "backend MQTT subscriber did not connect"

        bridge_client.connect(host, port, keepalive=30)
        bridge_client.loop_start()
        bridge_loop_started = True
        bridge.wait_until_connected(timeout=10)

        traci.start(
            [
                str(Path(sumo_home) / "bin" / ("sumo.exe" if os.name == "nt" else "sumo")),
                "--net-file",
                str(network_file),
                "--route-files",
                str(routes_file),
                "--step-length",
                "1",
                "--start",
                "--no-step-log",
                "true",
            ]
        )
        traci_started = True
        bridge.set_traci(traci)
        assert signal_id in traci.trafficlight.getIDList()
        assert signal_id in bridge.signals
        phase = bridge.signals[signal_id][0]
        minimum = next(
            p.minimum_green_s for p in bridge.signal_safety_configs[signal_id].phases
            if p.phase == phase
        )
        command = bus.publish(signal_id, phase, minimum, "live round-trip verification")

        deadline = time.monotonic() + 10
        while command.command_id not in bus.acks and time.monotonic() < deadline:
            traci.simulationStep()
            bridge.process_pending_commands()
            time.sleep(0.01)

        ack = bus.acks.get(command.command_id)
        assert ack is not None, f"no acknowledgement received for {command.command_id}"
        assert ack.applied is True
        assert ack.signal_id == signal_id
        assert ack.phase == phase
        assert ack.hold_s == command.hold_s
        assert traci.trafficlight.getPhase(signal_id) == phase
    finally:
        bus.close()
        if traci_started:
            traci.close()
        bridge_client.disconnect()
        if bridge_loop_started:
            bridge_client.loop_stop()
        subscriber.stop()
