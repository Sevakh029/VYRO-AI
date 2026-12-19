import argparse
import logging
from collections import OrderedDict
from collections.abc import Callable
from threading import Lock
from time import monotonic

import paho.mqtt.client as mqtt
from paho.mqtt.enums import CallbackAPIVersion
from paho.mqtt.properties import Properties
from paho.mqtt.reasoncodes import ReasonCode

logger = logging.getLogger(__name__)


class LatestMessageStore:
    def __init__(self, *, max_entities: int = 10000) -> None:
        if max_entities <= 0:
            raise ValueError("max_entities must be positive")
        self._max_entities = max_entities
        self._messages: dict[str, bytes] = {}
        self._messages_by_entity: dict[str, OrderedDict[str, bytes]] = {}
        self._lock = Lock()

    def put(self, topic: str, payload: bytes, entity_id: str | None = None) -> None:
        with self._lock:
            self._messages[topic] = payload
            if entity_id is not None:
                entities = self._messages_by_entity.get(topic)
                if entities is None:
                    entities = self._messages_by_entity[topic] = OrderedDict()
                entities[entity_id] = payload
                entities.move_to_end(entity_id)
                if len(entities) > self._max_entities:
                    entities.popitem(last=False)

    def get(self, topic: str) -> bytes | None:
        with self._lock:
            return self._messages.get(topic)

    def get_entities(self, topic: str) -> dict[str, bytes]:
        with self._lock:
            return dict(self._messages_by_entity.get(topic, {}))

    @property
    def latest(self) -> dict[str, bytes]:
        with self._lock:
            return dict(self._messages)


class MQTTSubscriber:
    def __init__(
        self,
        host: str = "127.0.0.1",
        port: int = 1883,
        topic: str = "vyro/v1/#",
        on_message: Callable[[str, bytes, bool], bool | str | None] | None = None,
        username: str | None = None,
        password: str | None = None,
    ) -> None:
        self.host = host
        self.port = port
        self.topic = topic
        self.store = LatestMessageStore()
        self._on_message = on_message
        self.connected = False
        self.ready = False
        self._subscription_mid: int | None = None
        self.client = mqtt.Client(CallbackAPIVersion.VERSION2)
        if username is not None:
            self.client.username_pw_set(username, password)
        self.client.on_connect = self._on_connect
        self.client.on_subscribe = self._on_subscribe
        self.client.on_disconnect = self._on_disconnect
        self.client.on_message = self._on_mqtt_message
        self.client.reconnect_delay_set(min_delay=1, max_delay=30)

    def _on_connect(
        self,
        client: mqtt.Client,
        userdata: object,
        flags: mqtt.ConnectFlags,
        reason_code: ReasonCode,
        properties: Properties | None,
    ) -> None:
        del userdata, flags, properties
        self.ready = False
        self._subscription_mid = None
        if reason_code.is_failure:
            self.connected = False
            logger.error("MQTT connection failed: %s", reason_code)
            return
        self.connected = True
        result, mid = client.subscribe(self.topic, qos=1)
        if result != mqtt.MQTT_ERR_SUCCESS:
            logger.error("MQTT subscription failed for %s", self.topic)
        else:
            self._subscription_mid = mid

    def _on_subscribe(
        self, client: mqtt.Client, userdata: object, mid: int,
        reason_codes: list[ReasonCode], properties: Properties | None,
    ) -> None:
        if not self.connected or mid != self._subscription_mid:
            return
        self._subscription_mid = None
        self.ready = bool(reason_codes) and all(not code.is_failure for code in reason_codes)
        if not self.ready:
            logger.error("Broker refused the subscription for %s", self.topic)

    def _on_disconnect(
        self,
        client: mqtt.Client,
        userdata: object,
        disconnect_flags: mqtt.DisconnectFlags,
        reason_code: ReasonCode,
        properties: Properties | None,
    ) -> None:
        del client, userdata, disconnect_flags, properties
        self.ready = False
        self._subscription_mid = None
        self.connected = False
        if reason_code.is_failure:
            logger.warning("MQTT disconnected unexpectedly: %s; reconnecting", reason_code)
        else:
            logger.info("MQTT disconnected")

    def _on_mqtt_message(
        self,
        client: mqtt.Client,
        userdata: object,
        message: mqtt.MQTTMessage,
    ) -> None:
        del client, userdata
        started = monotonic()
        payload = bytes(message.payload)
        topic = message.topic
        if isinstance(topic, bytes):
            topic = topic.decode("utf-8")
        accepted = True
        entity_id = None
        if self._on_message is not None:
            handler_started = monotonic()
            logger.debug("mqtt_subscriber handler_started topic=%s", topic)
            try:
                disposition = self._on_message(
                    topic,
                    payload,
                    bool(getattr(message, "retain", False)),
                )
            finally:
                logger.debug(
                    "mqtt_subscriber handler_finished topic=%s elapsed_ms=%.3f",
                    topic,
                    (monotonic() - handler_started) * 1000,
                )
            accepted = disposition is not False
            if isinstance(disposition, str):
                entity_id = disposition
        if accepted:
            self.store.put(topic, payload, entity_id)
        logger.debug(
            "mqtt_subscriber message_finished topic=%s accepted=%s elapsed_ms=%.3f",
            topic,
            accepted,
            (monotonic() - started) * 1000,
        )

    def start(self) -> None:
        try:
            self.client.connect_async(self.host, self.port)
            self.client.loop_start()
        except (OSError, mqtt.WebsocketConnectionError) as exc:
            logger.error("Unable to start MQTT subscriber: %s", exc)

    def stop(self) -> None:
        self.client.disconnect()
        self.client.loop_stop()

    def get_latest(self, topic: str) -> bytes | None:
        return self.store.get(topic)

    @property
    def latest_messages(self) -> dict[str, bytes]:
        return self.store.latest


def main() -> None:
    parser = argparse.ArgumentParser(description="Subscribe to VYRO MQTT messages")
    parser.add_argument("--host", default="127.0.0.1")
    parser.add_argument("--port", type=int, default=1883)
    parser.add_argument("--username", default=None)
    parser.add_argument("--password", default=None)
    args = parser.parse_args()

    subscriber = MQTTSubscriber(
        host=args.host,
        port=args.port,
        username=args.username,
        password=args.password,
    )
    subscriber.start()
    subscriber.client.loop_forever()


if __name__ == "__main__":
    main()
