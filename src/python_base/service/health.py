from dataclasses import dataclass


@dataclass(frozen=True, slots=True)
class HealthStatus:
    service: str
    version: str
    healthy: bool


class HealthService:
    """返回不触发外部连接的进程存活信息。"""

    def __init__(self, name: str, version: str) -> None:
        self._name = name
        self._version = version

    def check(self) -> HealthStatus:
        return HealthStatus(
            service=self._name,
            version=self._version,
            healthy=True,
        )
