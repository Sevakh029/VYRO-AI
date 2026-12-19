"""Bounded, authenticated QoS 1 smoke check against the configured broker."""

import argparse
import os
import secrets
import threading

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion


def round_trip(host: str, port: int, topic: str, timeout: float = 5.0) -> None:
    username, password = os.getenv("MQTT_USERNAME"), os.getenv("MQTT_PASSWORD")
    if bool(username) != bool(password):
        raise ValueError("Set both MQTT_USERNAME and MQTT_PASSWORD")
    client = mqtt.Client(CallbackAPIVersion.VERSION2)
    if username:
        client.username_pw_set(username, password)
    ready = threading.Event()
    delivered = threading.Event()
    payload = f"hello from VYRO {secrets.token_hex(12)}".encode()

    def connected(client, userdata, flags, reason_code, properties):
        if not reason_code.is_failure:
            client.subscribe(topic, qos=1)

    def subscribed(client, userdata, mid, codes, properties):
        if len(codes) == 1 and codes[0].value == 1:
            ready.set()

    def received(client, userdata, message):
        if message.topic == topic and message.payload == payload and not message.retain:
            delivered.set()

    client.on_connect = connected
    client.on_subscribe = subscribed
    client.on_message = received
    client.connect(host, port)
    client.loop_start()
    try:
        if not ready.wait(timeout):
            raise TimeoutError("MQTT connection or QoS 1 subscription failed")
        info = client.publish(topic, payload, qos=1)
        info.wait_for_publish(timeout=timeout)
        if not info.is_published() or not delivered.wait(timeout):
            raise TimeoutError("Missing MQTT acknowledgement or matching echo")
    finally:
        client.disconnect()
        client.loop_stop()


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--host", default=os.getenv("MQTT_HOST", "127.0.0.1"))
    parser.add_argument("--port", type=int, default=int(os.getenv("MQTT_PORT", "1883")))
    parser.add_argument("--topic", default="vyro/v1/hello")
    args = parser.parse_args()
    round_trip(args.host, args.port, args.topic)
    print("PASS MQTT hello, matched QoS 1 publication and delivery")


if __name__ == "__main__":
    main()
