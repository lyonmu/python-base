import asyncio
from typing import Any

from structlog.contextvars import bound_contextvars

from python_base.agents.factory import AgentFactory
from python_base.agents.models import AgentEventHandler, AgentResult, AgentTask
from python_base.common.codes import ResponseCode
from python_base.common.exceptions import AppException
from python_base.common.ids import IdGenerator
from python_base.common.logging import log


class AgentResultIdentityError(AppException):
    """表示 Agent 运行时返回了不属于当前委派任务的结果。"""

    def __init__(
        self,
        *,
        task_id: str,
        agent_name: str,
        actual_task_id: str,
        actual_agent_name: str,
    ) -> None:
        self.task_id = task_id
        self.agent_name = agent_name
        self.actual_task_id = actual_task_id
        self.actual_agent_name = actual_agent_name
        super().__init__(ResponseCode.AGENT_RESULT_IDENTITY_MISMATCH)


class AgentOrchestrator:
    """为预注册 Agent 创建任务并限制运行时并发。"""

    def __init__(
        self,
        factory: AgentFactory,
        ids: IdGenerator,
        max_concurrency: int,
    ) -> None:
        if max_concurrency < 1:
            raise ValueError("max_concurrency must be at least 1")
        self._factory = factory
        self._ids = ids
        self._semaphore = asyncio.Semaphore(max_concurrency)

    async def dispatch(
        self,
        agent_name: str,
        goal: str,
        context: dict[str, Any],
        request_id: str | None = None,
        parent_agent_id: str | None = None,
        event_handler: AgentEventHandler | None = None,
    ) -> AgentResult:
        """向预注册 Agent 委派任务并维护父子链路上下文。"""
        task = AgentTask(
            task_id=self._ids.new(),
            request_id=request_id,
            goal=goal,
            context=context,
            parent_agent_id=parent_agent_id,
        )
        async with self._semaphore:
            # 获得许可后才创建并运行，避免排队任务提前占用模型连接。
            runtime = self._factory.create(agent_name)
            log_context = dict(
                task_id=task.task_id,
                agent_id=agent_name,
                parent_agent_id=parent_agent_id,
            )
            if request_id is not None:
                log_context["request_id"] = request_id
            with bound_contextvars(**log_context):
                result = await runtime.run(task, event_handler)

        if result.task_id != task.task_id or result.agent_name != agent_name:
            log.error(
                "agent_result_identity_mismatch",
                expected_task_id=task.task_id,
                expected_agent_name=agent_name,
                actual_task_id=result.task_id,
                actual_agent_name=result.agent_name,
            )
            raise AgentResultIdentityError(
                task_id=task.task_id,
                agent_name=agent_name,
                actual_task_id=result.task_id,
                actual_agent_name=result.agent_name,
            )
        return result
