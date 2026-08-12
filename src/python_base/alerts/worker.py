from python_base.alerts.models import AlertProcessingResult
from python_base.alerts.pipeline import AlertPipeline
from python_base.alerts.queue import AlertQueue


class AlertWorker:
    """从队列消费 Alert 并维护消息确认语义。"""

    def __init__(self, queue: AlertQueue, pipeline: AlertPipeline) -> None:
        self._queue = queue
        self._pipeline = pipeline

    async def run_once(self) -> AlertProcessingResult:
        """消费一条 Alert，并根据处理结果确认或拒绝队列消息。"""
        alert = await self._queue.get()
        try:
            result = await self._pipeline.process(alert)
        except Exception as error:
            # reject 原因只使用异常类型，避免泄漏 Alert 或处理内容。
            await self._queue.reject(alert.alert_id, type(error).__name__)
            raise
        await self._queue.acknowledge(alert.alert_id)
        return result
