from pathlib import Path

PROJECT_ROOT = Path(__file__).resolve().parents[2]
COMPOSE_CONFIG = PROJECT_ROOT / "compose.yaml"
MOSQUITTO_CONFIG = PROJECT_ROOT / "mosquitto" / "config" / "mosquitto.conf"
ENTRYPOINT = PROJECT_ROOT / "mosquitto" / "entrypoint.sh"


def test_compose_starts_authenticated_mosquitto_before_backend() -> None:
    compose = COMPOSE_CONFIG.read_text(encoding="utf-8")

    assert "mosquitto:" in compose
    assert "backend:" in compose
    assert (
        "image: eclipse-mosquitto:2.0.22@sha256:"
        "81a6193ae693942a3231cd3ac52875b02b7e3a19da671b2fb4b55cc874c5b279"
    ) in compose
    assert 'MQTT_USERNAME: ${MQTT_USERNAME:?Set MQTT_USERNAME in .env}' in compose
    assert 'MQTT_PASSWORD: ${MQTT_PASSWORD:?Set MQTT_PASSWORD in .env}' in compose
    assert (
        "VYRO_CONTROLLED_SIGNAL_IDS: ${VYRO_CONTROLLED_SIGNAL_IDS:-"
        "11144080253,11144080256,11144080257,11282037248,12133698754,"
        "12133698755,12133698756,12133698757,3835488429}"
    ) in compose
    assert "VYRO_LLM_ADVISOR_URL: ${VYRO_LLM_ADVISOR_URL:-}" in compose
    assert (
        "VYRO_LLM_ADVISOR_MODEL: ${VYRO_LLM_ADVISOR_MODEL:-llama3.2:1b}"
        in compose
    )
    backend_dockerfile = (PROJECT_ROOT / "backend" / "Dockerfile").read_text(
        encoding="utf-8"
    )
    assert "python:3.11.9-slim@sha256:" in backend_dockerfile
    assert "COPY backend/requirements.lock ./backend/requirements.lock" in backend_dockerfile
    assert "--requirement backend/requirements.lock" in backend_dockerfile
    dashboard_dockerfile = (PROJECT_ROOT / "dashboard" / "Dockerfile").read_text(
        encoding="utf-8"
    )
    assert "node:22-alpine@sha256:" in dashboard_dockerfile
    assert "nginx:1.27-alpine@sha256:" in dashboard_dockerfile
    assert "COPY sim/signals.json ./sim/signals.json" in backend_dockerfile
    assert "COPY backend/logging.json ./logging.json" in backend_dockerfile
    assert '"--log-config", "/app/logging.json"' in backend_dockerfile
    assert "condition: service_healthy" in compose
    assert "127.0.0.1:1884:1883" in compose
    assert "127.0.0.1:8000:8000" in compose
    assert "dashboard:" in compose
    assert "dashboard/Dockerfile" in compose
    assert "127.0.0.1:5173:80" in compose
    dashboard_proxy = (PROJECT_ROOT / "dashboard" / "nginx.conf").read_text(
        encoding="utf-8"
    )
    assert "proxy_pass http://backend:8000/" in dashboard_proxy


def test_compose_checks_broker_and_backend_health() -> None:
    compose = COMPOSE_CONFIG.read_text(encoding="utf-8")

    assert "mosquitto_pub" in compose
    assert "http://127.0.0.1:8000/health" in compose
    assert "ws://127.0.0.1:8000/ws" in compose


def test_mosquitto_requires_credentials_and_creates_password_file() -> None:
    broker_config = MOSQUITTO_CONFIG.read_text(encoding="utf-8")
    entrypoint = ENTRYPOINT.read_text(encoding="utf-8")

    assert "allow_anonymous false" in broker_config
    assert "password_file /mosquitto/data/passwords" in broker_config
    assert "mosquitto_passwd -c" in entrypoint
