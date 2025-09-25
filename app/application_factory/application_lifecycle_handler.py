import sys
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.lifecycle_manager import LifecycleManager
from app.service_initialization_error import ServiceInitializationError


class ApplicationLifecycleHandler:
    def __init__(self, lifecycle_manager: LifecycleManager, logger):
        self._lifecycle_manager = lifecycle_manager
        self._logger = logger

    @asynccontextmanager
    async def handle_application_lifecycle(self, app: FastAPI):
        try:
            await self._lifecycle_manager.startup()
            yield
        except ServiceInitializationError:
            self._logger.critical("Service initialization failed. Shutting down application.")
            sys.exit(1)
        except Exception as e:
            self._logger.critical(f"Unexpected error during startup: {e}")
            sys.exit(1)
        finally:
            await self._lifecycle_manager.shutdown()
