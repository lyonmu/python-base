from typing import Protocol, runtime_checkable

from python_base.alerts.models import Alert


@runtime_checkable
class AlertConverger(Protocol):
    """定义标准告警进入分析前的收敛边界。"""

    async def converge(self, alert: Alert) -> tuple[Alert, ...]: ...


class PassThroughConverger:
    """在未配置收敛规则时让每条 Alert 原样进入分析。"""

    async def converge(self, alert: Alert) -> tuple[Alert, ...]:
        return (alert,)
