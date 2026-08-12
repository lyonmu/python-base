from typing import Protocol, runtime_checkable

from python_base.alerts.models import Alert


@runtime_checkable
class AlertQueue(Protocol):
    """定义告警入队、获取及消费结果确认边界。"""

    async def enqueue(self, alert: Alert) -> None: ...

    async def get(self) -> Alert: ...

    async def acknowledge(self, alert_id: str) -> None: ...

    async def reject(self, alert_id: str, reason: str) -> None: ...
