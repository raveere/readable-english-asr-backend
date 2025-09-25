from app.service_initialization_error import ServiceInitializationError
from app.application_state import ApplicationState
from app.service_descriptor import ServiceDescriptor
from app.ml_models.model_loader import ModelLoader
from app.services.redis_service import RedisService
from app.services.session_manager import SessionManager


class LifecycleManager:
    def __init__(self, logger):
        self._logger = logger
        self._state = ApplicationState.STARTING
        self._services = [
            ServiceDescriptor("Redis", RedisService),
            ServiceDescriptor("SessionManager", SessionManager),
            ServiceDescriptor("ModelLoader", ModelLoader, critical=False)
        ]

    async def startup(self) -> None:
        self._logger.info("Starting Readable English ASR Backend")
        await self._initialize_all_services()
        self._state = ApplicationState.RUNNING
        self._logger.info("All services initialized successfully")

    async def shutdown(self) -> None:
        self._logger.info("Shutting down services")
        self._state = ApplicationState.SHUTTING_DOWN
        await self._cleanup_all_services()
        self._logger.info("Application shutdown complete")

    async def _initialize_all_services(self) -> None:
        for service_descriptor in self._services:
            try:
                await self._initialize_service(service_descriptor)
            except Exception as e:
                if service_descriptor.critical:
                    self._state = ApplicationState.FAILED
                    raise ServiceInitializationError(
                        f"{service_descriptor.name} initialization failed"
                    ) from e
                self._logger.warning(f"Non-critical service {service_descriptor.name} failed: {e}")

    async def _initialize_service(self, service_descriptor: ServiceDescriptor) -> None:
        self._logger.info(f"Initializing {service_descriptor.name}...")

        if hasattr(service_descriptor.service, 'initialize'):
            await service_descriptor.service.initialize()
        elif hasattr(service_descriptor.service, 'load_all_models'):
            await service_descriptor.service.load_all_models()

        self._logger.info(f"{service_descriptor.name} initialized successfully")

    async def _cleanup_all_services(self) -> None:
        cleanup_services = [
            ServiceDescriptor("SessionManager", SessionManager),
            ServiceDescriptor("Redis", RedisService)
        ]

        for service_descriptor in cleanup_services:
            try:
                self._logger.info(f"Cleaning up {service_descriptor.name}...")
                await service_descriptor.service.cleanup()
                self._logger.info(f"{service_descriptor.name} cleaned up successfully")
            except Exception as e:
                self._logger.error(f"Error during {service_descriptor.name} cleanup: {e}")
