from typing import List

from app.config import settings


class CorsOriginProvider:
    @staticmethod
    def get_development_origins() -> List[str]:
        return [
            "http://localhost:3000",
            "http://localhost:3001",
            "http://localhost:8080",
            "http://127.0.0.1:3000",
            "http://127.0.0.1:3001",
            "http://127.0.0.1:8080",
        ]

    @staticmethod
    def get_production_origins() -> List[str]:
        return settings.cors_origins.split(",") if settings.cors_origins else []

    @classmethod
    def get_allowed_origins(cls) -> List[str]:
        return cls.get_development_origins() if settings.debug else cls.get_production_origins()
