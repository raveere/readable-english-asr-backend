from starlette.websockets import WebSocket, WebSocketDisconnect

from app.api.websocket import handle_connection


class WebSocketHandler:
    def __init__(self, logger):
        self._logger = logger

    async def handle_connection(self, websocket: WebSocket) -> None:
        try:
            await websocket.accept()
            self._logger.info(f"WebSocket connection accepted from {websocket.client}")
            await handle_connection(websocket)
        except WebSocketDisconnect:
            self._logger.info(f"WebSocket connection closed by client {websocket.client}")
        except Exception as e:
            self._logger.error(f"WebSocket error for client {websocket.client}: {e}")
            await self._close_websocket_safely(websocket)

    async def _close_websocket_safely(self, websocket: WebSocket) -> None:
        try:
            await websocket.close(code=1011, reason="Internal server error")
        except Exception:
            pass
