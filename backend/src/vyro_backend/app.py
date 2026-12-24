import asyncio
import json
import logging
import os
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Literal

from fastapi import FastAPI, HTTPException, WebSocket, WebSocketDisconnect
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel, Field
from vyro_controller.timing_model import DecisionTreeQueueModel

from .command_bus import AcknowledgementHandler, CommandBus, MQTTCommandPublisher
from .in_memory_state import InMemoryTrafficState
from .latency import LatencyHistogram
from .llm_advisor import (
    AdvisorUnavailableError,
    LocalOllamaAdvisor,
    TrafficAdvisory,
)
from .message_handler import MQTTMessageHandler
from .mqtt_subscriber import MQTTSubscriber
from .orchestrator import BackendOrchestrator
from .sqlite_logger import SQLiteMessageLogger
from .websocket_manager import WebSocketManager

logger = logging.getLogger(__name__)
websocket_manager = WebSocketManager()
traffic_state = InMemoryTrafficState()
command_latency = LatencyHistogram()
sqlite_message_logger = SQLiteMessageLogger(
    os.getenv("VYRO_SQLITE_DB_PATH", "data/vyro_messages.db")
)
mqtt_subscriber = MQTTSubscriber(
    host=os.getenv("MQTT_HOST", "127.0.0.1"),
    port=int(os.getenv("MQTT_PORT", "1883")),
    username=os.getenv("MQTT_USERNAME"),
    password=os.getenv("MQTT_PASSWORD"),
)
acknowledgement_bus = CommandBus(
    MQTTCommandPublisher(mqtt_subscriber.client),
    timeout_s=float(os.getenv("VYRO_COMMAND_ACK_TIMEOUT_S", "2")),
    command_logger=sqlite_message_logger.log_command_async,
    ack_logger=sqlite_message_logger.log_acknowledgement_async,
    latency_observer=command_latency.record_seconds,
)
mqtt_message_handler = MQTTMessageHandler(
    websocket_manager,
    sqlite_message_logger,
    traffic_state,
    AcknowledgementHandler(acknowledgement_bus),
)
mqtt_subscriber._on_message = mqtt_message_handler
timing_model_file = os.getenv("VYRO_TIMING_MODEL_FILE")
timing_model = None
if timing_model_file:
    model_document = json.loads(
        Path(timing_model_file).read_text(encoding="utf-8")
    )
    if not isinstance(model_document, dict):
        raise ValueError("VYRO_TIMING_MODEL_FILE must contain a JSON object")
    timing_model = DecisionTreeQueueModel.from_dict(model_document)
llm_advisor_url = os.getenv("VYRO_LLM_ADVISOR_URL")
llm_advisor = (
    LocalOllamaAdvisor(
        llm_advisor_url,
        model=os.getenv("VYRO_LLM_ADVISOR_MODEL", "llama3.2:1b"),
    )
    if llm_advisor_url
    else None
)
acknowledgement_bus.status_callback = lambda status: (
    mqtt_message_handler.broadcast_status(status),
    sqlite_message_logger.log_acknowledgement_status_async(status),
)
orchestrator = BackendOrchestrator(
    traffic_state,
    acknowledgement_bus,
    interval_s=float(os.getenv("VYRO_ORCHESTRATOR_INTERVAL_S", "1")),
    controlled_signal_ids=(
        id.strip()
        for id in os.getenv(
            "VYRO_CONTROLLED_SIGNAL_IDS",
            "11144080253",
        ).split(",")
        if id.strip()
    ),
    signal_config_path=os.getenv(
        "VYRO_SIGNALS_CONFIG",
        str(__import__("pathlib").Path(__file__).resolve().parents[3] / "sim" / "signals.json"),
    ),
    decision_logger=sqlite_message_logger.log_decision_async,
    timing_model=timing_model,
    decision_callback=lambda decision: mqtt_message_handler.broadcast_status(
        {
            **decision,
            "schema_version": "0.2",
            "topic": "vyro/v1/controller/decision",
            "ts_utc": (
                str(decision["timestamp"])
                .replace("+00:00", "Z")
            ),
        }
    ),
)


@asynccontextmanager
async def lifespan(app: FastAPI):
    del app
    mqtt_message_handler.activate(asyncio.get_running_loop())
    try:
        await asyncio.to_thread(mqtt_subscriber.start)
        yield
    finally:
        mqtt_message_handler.deactivate()
        await asyncio.to_thread(mqtt_subscriber.stop)
        orchestrator.stop()
        await asyncio.to_thread(sqlite_message_logger.close)


app = FastAPI(title="VYRO Backend", version="0.1.0", lifespan=lifespan)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


class ScenarioRequest(BaseModel):
    name: str = Field(default="normal", min_length=1, max_length=64)
    action: str = Field(default="start", pattern="^(start|stop|reset)$")
    policy: Literal["fixed", "vyro"] = "fixed"


@app.get("/health")
async def health() -> dict[str, str | bool]:
    return {
        "status": "ok",
        "mqtt_connected": str(mqtt_subscriber.ready).lower(),
        "timing_model_loaded": timing_model is not None,
        "llm_advisor_configured": llm_advisor is not None,
    }


@app.post("/ai/advisory", response_model=TrafficAdvisory)
async def ai_advisory() -> TrafficAdvisory:
    if llm_advisor is None:
        raise HTTPException(
            status_code=503,
            detail="Local AI advisor is not configured",
        )
    now = datetime.now(UTC)
    observations: list[tuple[str, int]] = []
    for signal_id, state in traffic_state.latest_intersections().items():
        age_s = (now - state.timestamp).total_seconds()
        counts = state.lane_queue_counts or state.detector_counts
        if -1 <= age_s <= 5 and counts:
            observations.append((signal_id, sum(counts.values())))
    if not observations:
        raise HTTPException(
            status_code=409,
            detail="No fresh detector-count observations are available",
        )
    try:
        return await asyncio.to_thread(llm_advisor.advise, observations)
    except AdvisorUnavailableError as exc:
        logger.exception("Local AI advisor request failed")
        raise HTTPException(
            status_code=502,
            detail="Local AI advisor did not return a valid advisory",
        ) from exc


@app.get("/state")
async def state() -> dict[str, object]:
    return traffic_state.snapshot()


@app.get("/metrics/command-latency")
async def command_latency_metrics() -> dict[str, object]:
    return command_latency.snapshot()


@app.get("/metrics/command-status")
async def command_status_metrics() -> dict[str, int | bool]:
    return {
        **acknowledgement_bus.status_snapshot(),
        "orchestrator_running": orchestrator.is_running(),
    }


@app.get("/metrics/ingestion")
async def ingestion_metrics() -> dict[str, dict[str, int]]:
    return mqtt_message_handler.ingestion_snapshot()


@app.get("/metrics/persistence")
async def persistence_metrics() -> dict[str, object]:
    return sqlite_message_logger.metrics_snapshot()


@app.post("/scenario")
async def scenario(request: ScenarioRequest) -> dict[str, object]:
    status = "stopped"
    if request.action == "start":
        status = "running"
        if request.policy == "vyro":
            orchestrator.start()
        else:
            orchestrator.stop()
    elif request.action == "reset":
        status = "stopped"
        orchestrator.stop()
        traffic_state.reset()
        # A scenario reset cannot retract commands already sent. Keep their
        # correlation and timers until the matching ack or normal timeout.
        request.policy = "fixed"
    elif request.action == "stop":
        orchestrator.stop()
    traffic_state.set_scenario(request.name, status, request.policy)
    return traffic_state.snapshot()["scenario"]


@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket) -> None:
    await websocket_manager.connect(websocket)
    try:
        while True:
            message = await websocket.receive()
            if message["type"] == "websocket.disconnect":
                break
    except WebSocketDisconnect:
        pass
    finally:
        websocket_manager.disconnect(websocket)
