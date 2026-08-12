from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class Alert(BaseModel):
    """描述完成标识和接收时间规范化后的标准告警。"""

    model_config = ConfigDict(frozen=True)

    alert_id: str
    request_id: str | None = None
    source: str
    title: str
    severity: str
    raw_payload: dict[str, Any]
    received_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @field_validator("received_at")
    @classmethod
    def normalize_received_at(cls, value: datetime) -> datetime:
        """拒绝无时区时间，并把有效接收时间统一转换为 UTC。"""
        if value.utcoffset() is None:
            raise ValueError("received_at must include timezone information")
        return value.astimezone(UTC)
