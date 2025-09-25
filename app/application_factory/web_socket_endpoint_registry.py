from fastapi import FastAPI
from starlette.websockets import WebSocket

from app.web_socket_handler import WebSocketHandler


class WebSocketEndpointRegistry:
    def __init__(self, logger):
        self._logger = logger

    def register_all_endpoints(self, app: FastAPI) -> None:
        self._register_asr_endpoint(app)

    def _register_asr_endpoint(self, app: FastAPI) -> None:
        @app.websocket("/ws/asr")
        async def websocket_endpoint(websocket: WebSocket) -> None:
            websocket_handler = WebSocketHandler(self._logger)
            await websocket_handler.handle_connection(websocket)
