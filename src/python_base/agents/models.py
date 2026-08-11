from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any, Literal, Protocol, runtime_checkable

from pydantic import BaseModel, ConfigDict, Field, field_validator


class AgentSpec(BaseModel):
    """描述预注册 Agent 及其能力引用。"""

    model_config = ConfigDict(frozen=True)

    name: str = Field(min_length=1, pattern=r"^[a-z][a-z0-9_-]*$")
    description: str
    system_prompt: str
    model_ref: str
    tool_names: tuple[str, ...] = ()
    mcp_names: tuple[str, ...] = ()
    skill_names: tuple[str, ...] = ()


class AgentTask(BaseModel):
    """描述交给 Agent 运行时执行的任务。"""

    model_config = ConfigDict(frozen=True)

    task_id: str
    request_id: str | None = None
    goal: str
    context: dict[str, Any] = Field(default_factory=dict)
    parent_agent_id: str | None = None


class AgentResult(BaseModel):
    """描述 Agent 运行时的最终执行结果。"""

    model_config = ConfigDict(frozen=True)

    task_id: str
    agent_name: str
    parent_agent_id: str | None = None
    status: Literal["success", "failed"]
    content: Any = None
    error: str | None = None


class AgentEvent(BaseModel):
    """描述按 sequence 排序的 Agent 执行事件。"""

    model_config = ConfigDict(frozen=True)

    sequence: int = Field(ge=0)
    kind: Literal["system", "user", "assistant", "tool", "mcp", "error"]
    role: str
    agent_id: str
    parent_agent_id: str | None = None
    content: Any
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

    @field_validator("created_at")
    @classmethod
    def normalize_created_at(cls, value: datetime) -> datetime:
        """拒绝无时区时间，并把有效时间统一转换为 UTC。"""
        if value.utcoffset() is None:
            raise ValueError("created_at must include timezone information")
        return value.astimezone(UTC)


AgentEventHandler = Callable[[AgentEvent], Awaitable[None]]


@runtime_checkable
class AgentRuntime(Protocol):
    """隔离具体 Agent 框架的异步运行时边界。"""

    async def run(
        self,
        task: AgentTask,
        event_handler: AgentEventHandler | None = None,
    ) -> AgentResult: ...
