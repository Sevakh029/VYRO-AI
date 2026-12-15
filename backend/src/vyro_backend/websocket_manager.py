import asyncio
import logging
from threading import Lock

from fastapi import WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)

class WebSocketManager:
    def __init__(self) -> None:
        self._connections: set[WebSocket] = set()
        self._connections_lock = Lock()

    async def connect(self, websocket: WebSocket) -> None:
        await websocket.accept()
        with self._connections_lock:
            self._connections.add(websocket)

    def disconnect(self, websocket: WebSocket) -> None:
        with self._connections_lock:
            self._connections.discard(websocket)

    @property
    def has_connections(self) -> bool:
        with self._connections_lock:
            return bool(self._connections)

    async def broadcast(self, message: dict[str, object]) -> None:
        with self._connections_lock:
            connections = tuple(self._connections)
        await asyncio.gather(
            *(self._send_to_client(websocket, message) for websocket in connections)
        )

    async def _send_to_client(
        self, websocket: WebSocket, message: dict[str, object]
    ) -> None:
        try:
            await websocket.send_json(message)
        except (OSError, RuntimeError, WebSocketDisconnect):
            self.disconnect(websocket)
            logger.info("Removed a disconnected WebSocket client")
