from typing import Protocol, runtime_checkable

from python_base.agents.models import AgentResult
from python_base.alerts.models import Alert


@runtime_checkable
class ChannelRouter(Protocol):
    """根据标准告警与分析结果异步选择目标 Channel。"""

    async def route(
        self,
        alert: Alert,
        result: AgentResult,
    ) -> tuple[str, ...]: ...
