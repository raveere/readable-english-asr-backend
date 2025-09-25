from fastapi import FastAPI
from starlette.middleware.cors import CORSMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware

from app.config import settings
from app.cors_origin_provider import CorsOriginProvider


class MiddlewareConfigurator:
    @staticmethod
    def configure_security_middleware(app: FastAPI) -> None:
        if not settings.debug:
            allowed_hosts = settings.allowed_hosts.split(",") if settings.allowed_hosts else ["*"]
            app.add_middleware(TrustedHostMiddleware, allowed_hosts=allowed_hosts)

    @staticmethod
    def configure_cors_middleware(app: FastAPI) -> None:
        cors_origins = CorsOriginProvider.get_allowed_origins()
        app.add_middleware(
            CORSMiddleware,
            allow_origins=cors_origins,
            allow_credentials=False,
            allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
            allow_headers=["Content-Type", "Authorization", "X-Requested-With"],
        )
