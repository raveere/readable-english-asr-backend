from fastapi import FastAPI

from app.api import health, rest


class RouteRegistry:
    @staticmethod
    def register_all_routes(app: FastAPI) -> None:
        RouteRegistry._register_health_routes(app)
        RouteRegistry._register_api_routes(app)

    @staticmethod
    def _register_health_routes(app: FastAPI) -> None:
        app.include_router(health.router, prefix="/health", tags=["health"])

    @staticmethod
    def _register_api_routes(app: FastAPI) -> None:
        app.include_router(rest.router, prefix="/api/v1", tags=["api"])
