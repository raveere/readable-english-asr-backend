from app.application_factory.development_environment import DevelopmentEnvironment
from app.application_factory.environment_strategy import EnvironmentStrategy
from app.application_factory.production_environment import ProductionEnvironment
from app.config import settings


class EnvironmentStrategyFactory:
    @staticmethod
    def create() -> EnvironmentStrategy:
        return DevelopmentEnvironment() if settings.debug else ProductionEnvironment()
