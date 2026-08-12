from typing import Protocol, runtime_checkable

from python_base.webhooks.models import AlertDraft, WebhookEnvelope


@runtime_checkable
class WebhookAdapter(Protocol):
    """定义供应商 Webhook 转换为统一告警草稿的边界。"""

    def decode(self, envelope: WebhookEnvelope) -> AlertDraft: ...
