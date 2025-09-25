import sys

import uvicorn

from app.config import settings
from app.utils.logger import setup_logger


class ServerRunner:
    def __init__(self):
        self._logger = setup_logger(__name__)

    def run_server(self) -> None:
        try:
            self._logger.info(f"Starting server on {settings.host}:{settings.port}")
            uvicorn.run(
                app="app.main:app",
                host=settings.host,
                port=settings.port,
                reload=settings.debug,
                workers=self._get_worker_count(),
                log_level=self._get_log_level(),
                access_log=settings.debug,
            )
        except Exception as e:
            self._logger.critical(f"Failed to start server: {e}")
            sys.exit(1)

    def _get_worker_count(self) -> int:
        return 1 if settings.debug else settings.workers

    def _get_log_level(self) -> str:
        return "debug" if settings.debug else "info"
