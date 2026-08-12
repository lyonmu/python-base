from python_base.common.codes import ResponseCode
from python_base.common.exceptions import AppException
from python_base.webhooks.adapters import WebhookAdapter
from python_base.webhooks.models import AlertDraft, WebhookEnvelope


class _ValidatedWebhookAdapter:
    """在适配边界校验协议实现返回的是告警草稿。"""

    def __init__(self, adapter: WebhookAdapter) -> None:
        self._adapter = adapter

    def decode(self, envelope: WebhookEnvelope) -> AlertDraft:
        draft = self._adapter.decode(envelope)
        if not isinstance(draft, AlertDraft):
            raise TypeError("WebhookAdapter.decode must return AlertDraft")
        return draft


class WebhookAdapterRegistry:
    """按唯一来源注册并查找经过输出校验的 Webhook 适配器。"""

    def __init__(self) -> None:
        self._items: dict[str, _ValidatedWebhookAdapter] = {}

    def register(self, source: str, adapter: WebhookAdapter) -> None:
        if source in self._items:
            raise AppException(ResponseCode.WEBHOOK_SOURCE_ALREADY_REGISTERED)
        self._items[source] = _ValidatedWebhookAdapter(adapter)

    def get(self, source: str) -> WebhookAdapter:
        try:
            return self._items[source]
        except KeyError as error:
            raise AppException(
                ResponseCode.WEBHOOK_SOURCE_NOT_FOUND,
                data={"source": source},
            ) from error
