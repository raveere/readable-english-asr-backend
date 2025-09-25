from typing import Protocol


class EnvironmentStrategy(Protocol):
    def get_docs_url(self) -> str:
        pass

    def get_redoc_url(self) -> str:
        pass
