from datetime import UTC, datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class ConversationEntry(BaseModel):
    """保留单个 Agent 事件的原始对话内容。"""

    model_config = ConfigDict(frozen=True)

    sequence: int = Field(ge=0)
    kind: str
    role: str
    content: Any
    created_at: datetime


class AnalysisRecord(BaseModel):
    """描述一次告警分析的完整结果与对话。"""

    model_config = ConfigDict(frozen=True)

    record_id: str
    alert_id: str
    task_id: str
    agent_name: str
    parent_agent_id: str | None = None
    status: str
    final_result: Any
    started_at: datetime
    completed_at: datetime
    conversation: tuple[ConversationEntry, ...]

    @field_validator("started_at", "completed_at")
    @classmethod
    def normalize_record_time(cls, value: datetime) -> datetime:
        """拒绝无时区时间，并把记录边界时间统一转换为 UTC。"""
        if value.utcoffset() is None:
            raise ValueError("record time must include timezone information")
        return value.astimezone(UTC)
