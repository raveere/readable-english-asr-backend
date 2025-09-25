from dataclasses import dataclass


@dataclass(frozen=True)
class ServiceDescriptor:
    name: str
    service: type
    critical: bool = True
