from python_base.alerts.models import Alert
from python_base.alerts.normalizer import AlertNormalizer
from python_base.alerts.queue import AlertQueue
from python_base.common.codes import ResponseCode
from python_base.common.exceptions import AppException
from python_base.webhooks.models import WebhookEnvelope
from python_base.webhooks.registry import WebhookAdapterRegistry


class AlertService:
    """把入站载荷转换为标准 Alert，并在队列确认后返回接收凭据。"""

    def __init__(
        self,
        adapters: WebhookAdapterRegistry,
        normalizer: AlertNormalizer,
        queue: AlertQueue | None,
    ) -> None:
        self._adapters = adapters
        self._normalizer = normalizer
        self._queue = queue

    async def receive(self, envelope: WebhookEnvelope) -> Alert:
        if self._queue is None:
            raise AppException(ResponseCode.ALERT_QUEUE_NOT_CONFIGURED)
        draft = self._adapters.get(envelope.source).decode(envelope)
        alert = self._normalizer.normalize(draft, envelope.request_id)
        try:
            await self._queue.enqueue(alert)
        except Exception as error:
            raise AppException(ResponseCode.ALERT_ENQUEUE_FAILED) from error
        return alert
