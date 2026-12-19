import os
import shutil
import subprocess
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]


def test_compose_declares_mosquitto_and_backend() -> None:
    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")

    assert "mosquitto:" in compose
    assert "backend:" in compose
    assert "condition: service_healthy" in compose
    assert "MQTT_HOST: mosquitto" in compose
    assert "127.0.0.1:8000:8000" in compose
    assert "127.0.0.1:1884:1883" in compose
    assert "dashboard:" in compose


def test_compose_mosquitto_healthcheck_requires_auth() -> None:
    compose = (ROOT / "compose.yaml").read_text(encoding="utf-8")

    assert "mosquitto_pub" in compose
    assert "-u" in compose
    assert "-P" in compose
    assert "$MQTT_USERNAME" in compose
    assert "$MQTT_PASSWORD" in compose
    assert "MQTT_USERNAME" in compose
    assert "MQTT_PASSWORD" in compose


def test_docker_compose_config_when_docker_is_available() -> None:
    docker = shutil.which("docker")
    if docker is None:
        return

    result = subprocess.run(
        [docker, "compose", "-f", str(ROOT / "compose.yaml"), "config", "--quiet"],
        cwd=ROOT,
        env={**os.environ, "MQTT_USERNAME": "compose_test", "MQTT_PASSWORD": "unused"},
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )

    assert result.returncode == 0, result.stderr
