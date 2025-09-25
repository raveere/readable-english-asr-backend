from fastapi import FastAPI

from app.application_factory.application_builder import ApplicationBuilder

class ApplicationDirector:

    def __init__(self, builder: ApplicationBuilder):
        self._builder = builder

    def construct_application(self) -> FastAPI:
        app = self._builder.build_base_application()
        self._builder.add_middleware(app)
        self._builder.register_routes(app)
        self._builder.add_websocket_endpoints(app)
        return app
