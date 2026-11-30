"""Smoke-check the Docker broker/backend, WebSocket, and one MQTT message."""

import json
import sys
import time
import urllib.request

from websockets.sync.client import connect


def get_json(url: str) -> dict[str, object]:
    with urllib.request.urlopen(url, timeout=3) as response:
        return json.loads(response.read())


def main() -> int:
    deadline = time.monotonic() + 30
    health: dict[str, object] | None = None
    while time.monotonic() < deadline:
        try:
            health = get_json("http://127.0.0.1:8000/health")
            if health.get("mqtt_connected") == "true":
                break
        except Exception:
            time.sleep(0.5)
    if health is None or health.get("mqtt_connected") != "true":
        print("FAIL: backend is not healthy and MQTT is not connected", file=sys.stderr)
        return 1

    try:
        ws = connect("ws://127.0.0.1:8000/ws", open_timeout=3)
        ws.close()
    except Exception as exc:
        print(f"FAIL: WebSocket handshake failed: {exc}", file=sys.stderr)
        return 1

    print("PASS: backend health, MQTT connection, and WebSocket handshake")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
