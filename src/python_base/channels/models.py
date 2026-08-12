from dataclasses import dataclass
from typing import Any, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict


class ChannelMessage(BaseModel):
    """描述发送给 Channel 的告警分析消息。"""

    model_config = ConfigDict(frozen=True)

    alert_id: str
    analysis: Any


class DeliveryResult(BaseModel):
    """描述一个目标 Channel 的独立投递结果。"""

    model_config = ConfigDict(frozen=True)

    channel_name: str
    success: bool
    error: str | None = None


@runtime_checkable
class ChannelSender(Protocol):
    """隔离具体 Channel 发送实现的异步边界。"""

    async def send(self, message: ChannelMessage) -> DeliveryResult: ...


@dataclass(frozen=True)
class ChannelSpec:
    """关联唯一 Channel 名称及其发送器。"""

    name: str
    sender: ChannelSender
