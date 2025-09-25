from fastapi import FastAPI

from app.application_factory.application_director import ApplicationDirector
from app.application_factory.application_lifecycle_handler import ApplicationLifecycleHandler
from app.application_factory.fast_api_application_builder import FastApiApplicationBuilder
from app.lifecycle_manager import LifecycleManager
from app.utils.logger import setup_logger

class ApplicationFactory:

    def __init__(self):
        self._logger = setup_logger(__name__)
        self._lifecycle_manager = LifecycleManager(self._logger)
        self._lifecycle_handler = ApplicationLifecycleHandler(self._lifecycle_manager, self._logger)

    def create_application(self) -> FastAPI:
        builder = FastApiApplicationBuilder(self._lifecycle_handler)
        director = ApplicationDirector(builder)
        return director.construct_application()
