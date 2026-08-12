from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class WebhookEnvelope(BaseModel):
    """保存进入适配器前的原始 Webhook 请求数据。"""

    model_config = ConfigDict(frozen=True)

    source: str
    payload: dict[str, Any]
    headers: dict[str, str] = Field(default_factory=dict)
    request_id: str | None = None


class AlertDraft(BaseModel):
    """描述适配器解码后、尚未分配标准标识的告警。"""

    model_config = ConfigDict(frozen=True)

    source: str
    title: str
    severity: str
    payload: dict[str, Any]
