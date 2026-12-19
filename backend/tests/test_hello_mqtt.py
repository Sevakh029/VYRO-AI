from types import SimpleNamespace

import pytest
from vyro_backend import hello_mqtt


def test_incomplete_credentials_fail_before_connection(monkeypatch):
    monkeypatch.setenv("MQTT_USERNAME", "example")
    monkeypatch.delenv("MQTT_PASSWORD", raising=False)
    with pytest.raises(ValueError, match="both"):
        hello_mqtt.round_trip("127.0.0.1", 1883, "hello")


@pytest.mark.parametrize("failure", ["none", "retained", "wrong", "noack", "denied"])
def test_hello_requires_own_live_message_and_ack(monkeypatch, failure):
    class Client:
        stopped = False

        def username_pw_set(self, user, password):
            assert (user, password) == ("example", "fixture")

        def connect(self, host, port):
            assert (host, port) == ("127.0.0.1", 1883)

        def loop_start(self):
            self.on_connect(self, None, None, SimpleNamespace(is_failure=False), None)

        def subscribe(self, topic, qos):
            assert topic == "hello" and qos == 1
            self.on_subscribe(
                self, None, 1, [SimpleNamespace(value=128 if failure == "denied" else 1)], None
            )

        def publish(self, topic, payload, qos):
            assert qos == 1 and failure != "denied"
            msg = SimpleNamespace(
                topic=topic,
                payload=payload if failure != "wrong" else b"old",
                retain=failure == "retained",
            )
            self.on_message(self, None, msg)
            return SimpleNamespace(
                wait_for_publish=lambda timeout: None, is_published=lambda: failure != "noack"
            )

        def disconnect(self):
            pass

        def loop_stop(self):
            self.stopped = True

    client = Client()
    monkeypatch.setenv("MQTT_USERNAME", "example")
    monkeypatch.setenv("MQTT_PASSWORD", "fixture")
    monkeypatch.setattr(hello_mqtt.mqtt, "Client", lambda version: client)
    if failure == "none":
        hello_mqtt.round_trip("127.0.0.1", 1883, "hello", 0.01)
    else:
        with pytest.raises(TimeoutError):
            hello_mqtt.round_trip("127.0.0.1", 1883, "hello", 0.01)
    assert client.stopped
