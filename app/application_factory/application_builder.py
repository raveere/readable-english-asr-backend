from abc import ABC, abstractmethod

from fastapi import FastAPI

class ApplicationBuilder(ABC):

    @abstractmethod
    def build_base_application(self) -> FastAPI:
        pass

    @abstractmethod
    def add_middleware(self, app: FastAPI) -> None:
        pass

    @abstractmethod
    def register_routes(self, app: FastAPI) -> None:
        pass

    @abstractmethod
    def add_websocket_endpoints(self, app: FastAPI) -> None:
        pass
