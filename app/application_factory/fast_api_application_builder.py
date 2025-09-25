from fastapi import FastAPI

from app.application_factory.application_builder import ApplicationBuilder
from app.application_factory.application_lifecycle_handler import ApplicationLifecycleHandler
from app.application_factory.application_metadata import ApplicationMetadata
from app.application_factory.environment_strategy_factory import EnvironmentStrategyFactory
from app.application_factory.route_registry import RouteRegistry
from app.application_factory.web_socket_endpoint_registry import WebSocketEndpointRegistry
from app.middleware_configurator import MiddlewareConfigurator
from app.utils.logger import setup_logger

class FastApiApplicationBuilder(ApplicationBuilder):

    def __init__(self, lifecycle_handler: ApplicationLifecycleHandler):
        self._lifecycle_handler = lifecycle_handler
        self._metadata = ApplicationMetadata()
        self._environment_strategy = EnvironmentStrategyFactory.create()

    def build_base_application(self) -> FastAPI:
        return FastAPI(
            title=self._metadata.title,
            description=self._metadata.description,
            version=self._metadata.version,
            docs_url=self._environment_strategy.get_docs_url(),
            redoc_url=self._environment_strategy.get_redoc_url(),
            lifespan=self._lifecycle_handler.handle_application_lifecycle,
        )

    def add_middleware(self, app: FastAPI) -> None:
        MiddlewareConfigurator.configure_security_middleware(app)
        MiddlewareConfigurator.configure_cors_middleware(app)

    def register_routes(self, app: FastAPI) -> None:
        RouteRegistry.register_all_routes(app)

    def add_websocket_endpoints(self, app: FastAPI) -> None:
        websocket_registry = WebSocketEndpointRegistry(setup_logger(__name__))
        websocket_registry.register_all_endpoints(app)
