from dataclasses import dataclass


@dataclass(frozen=True)
class ApplicationMetadata:
    title: str = "Readable English ASR API"
    description: str = "Real-time Speech-to-Text API with WebSocket support"
    version: str = "1.0.0"
