import asyncio

from python_base.channels.models import ChannelMessage, DeliveryResult
from python_base.channels.registry import ChannelRegistry
from python_base.common.logging import log


class ChannelDispatcher:
    """并发投递 Channel，并保留请求顺序和独立结果。"""

    def __init__(self, registry: ChannelRegistry) -> None:
        self._registry = registry

    async def dispatch(
        self,
        names: tuple[str, ...],
        message: ChannelMessage,
    ) -> tuple[DeliveryResult, ...]:
        """并发投递多个 Channel，并保留每个目标的独立结果。"""

        async def deliver(name: str) -> DeliveryResult:
            try:
                result = await self._registry.get(name).sender.send(message)
                if result.channel_name != name:
                    raise ValueError("sender result channel does not match target")
                return result
            except Exception:
                log.error(
                    "channel_delivery_failed",
                    channel=name,
                    alert_id=message.alert_id,
                )
                return DeliveryResult(
                    channel_name=name,
                    success=False,
                    error="delivery failed",
                )

        return tuple(await asyncio.gather(*(deliver(name) for name in names)))
