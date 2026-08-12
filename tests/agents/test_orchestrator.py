import asyncio
import unittest
from typing import Any
from uuid import UUID

from structlog.contextvars import (
    bind_contextvars,
    clear_contextvars,
    get_contextvars,
)

from python_base.agents.models import (
    AgentEventHandler,
    AgentResult,
    AgentTask,
)
from python_base.agents.orchestrator import (
    AgentOrchestrator,
    AgentResultIdentityError,
)
from python_base.common.codes import ResponseCode
from python_base.common.exceptions import AppException
from python_base.common.ids import IdGenerator


class RecordingRuntime:
    def __init__(
        self,
        agent_name: str,
        *,
        task_id: str | None = None,
        gate: asyncio.Event | None = None,
        activity: dict[str, int] | None = None,
    ) -> None:
        self.agent_name = agent_name
        self.result_task_id = task_id
        self.gate = gate
        self.activity = activity
        self.tasks: list[AgentTask] = []
        self.event_handlers: list[AgentEventHandler | None] = []
        self.log_contexts: list[dict[str, Any]] = []

    async def run(
        self,
        task: AgentTask,
        event_handler: AgentEventHandler | None = None,
    ) -> AgentResult:
        self.tasks.append(task)
        self.event_handlers.append(event_handler)
        self.log_contexts.append(get_contextvars())
        if self.activity is not None:
            self.activity["active"] += 1
            self.activity["maximum"] = max(
                self.activity["maximum"], self.activity["active"]
            )
            self.activity["started"] += 1
        try:
            if self.gate is not None:
                await self.gate.wait()
        finally:
            if self.activity is not None:
                self.activity["active"] -= 1
        return AgentResult(
            task_id=self.result_task_id or task.task_id,
            agent_name=self.agent_name,
            parent_agent_id=task.parent_agent_id,
            status="success",
        )


class RecordingFactory:
    def __init__(self, runtime_factory: Any) -> None:
        self.runtime_factory = runtime_factory
        self.created_names: list[str] = []
        self.runtimes: list[RecordingRuntime] = []

    def create(self, name: str) -> RecordingRuntime:
        self.created_names.append(name)
        runtime = self.runtime_factory(name)
        self.runtimes.append(runtime)
        return runtime


class RaisingRuntime:
    async def run(
        self,
        task: AgentTask,
        event_handler: AgentEventHandler | None = None,
    ) -> AgentResult:
        raise RuntimeError("runtime failed")


class FailOnceFactory(RecordingFactory):
    def __init__(self, *, fail_create: bool = False, fail_run: bool = False) -> None:
        super().__init__(RecordingRuntime)
        self.fail_create = fail_create
        self.fail_run = fail_run

    def create(self, name: str) -> RecordingRuntime:
        if self.fail_create:
            self.fail_create = False
            raise RuntimeError("factory failed")
        if self.fail_run:
            self.fail_run = False
            return RaisingRuntime()
        return super().create(name)


class AgentOrchestratorTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self) -> None:
        clear_contextvars()

    def tearDown(self) -> None:
        clear_contextvars()

    def test_rejects_non_positive_max_concurrency(self):
        factory = RecordingFactory(RecordingRuntime)

        for max_concurrency in (0, -1):
            with self.subTest(max_concurrency=max_concurrency):
                with self.assertRaisesRegex(
                    ValueError, "max_concurrency must be at least 1"
                ):
                    AgentOrchestrator(factory, IdGenerator(), max_concurrency)

    async def test_dispatch_creates_unique_uuid4_tasks_and_propagates_context(self):
        factory = RecordingFactory(RecordingRuntime)
        orchestrator = AgentOrchestrator(factory, IdGenerator(), max_concurrency=2)
        context = {"alert_id": 42}

        first = await orchestrator.dispatch(
            "analyzer",
            "Analyze alert",
            context,
            request_id="request-1",
            parent_agent_id="coordinator",
        )
        second = await orchestrator.dispatch("analyzer", "Analyze again", {})

        first_task = factory.runtimes[0].tasks[0]
        second_task = factory.runtimes[1].tasks[0]
        self.assertEqual(UUID(first_task.task_id).version, 4)
        self.assertEqual(UUID(second_task.task_id).version, 4)
        self.assertNotEqual(first_task.task_id, second_task.task_id)
        self.assertEqual(first_task.request_id, "request-1")
        self.assertEqual(first_task.parent_agent_id, "coordinator")
        self.assertEqual(first_task.context, context)
        self.assertEqual(first.task_id, first_task.task_id)
        self.assertEqual(second.task_id, second_task.task_id)

    async def test_dispatch_forwards_the_same_event_handler_to_runtime(self):
        factory = RecordingFactory(RecordingRuntime)
        orchestrator = AgentOrchestrator(factory, IdGenerator(), max_concurrency=1)

        async def event_handler(event: Any) -> None:
            pass

        await orchestrator.dispatch(
            "analyzer", "Analyze alert", {}, event_handler=event_handler
        )

        self.assertIs(factory.runtimes[0].event_handlers[0], event_handler)

    async def test_dispatch_limits_runtime_creation_and_execution_concurrency(self):
        gate = asyncio.Event()
        activity = {"active": 0, "maximum": 0, "started": 0}
        factory = RecordingFactory(
            lambda name: RecordingRuntime(name, gate=gate, activity=activity)
        )
        orchestrator = AgentOrchestrator(factory, IdGenerator(), max_concurrency=2)

        pending = [
            asyncio.create_task(orchestrator.dispatch("analyzer", str(index), {}))
            for index in range(4)
        ]
        while activity["started"] < 2:
            await asyncio.sleep(0)

        self.assertEqual(activity["maximum"], 2)
        self.assertEqual(factory.created_names, ["analyzer", "analyzer"])

        gate.set()
        await asyncio.gather(*pending)
        self.assertEqual(activity["maximum"], 2)
        self.assertEqual(len(factory.created_names), 4)

    async def test_dispatch_binds_runtime_log_context_and_restores_outer_context(self):
        factory = RecordingFactory(RecordingRuntime)
        orchestrator = AgentOrchestrator(factory, IdGenerator(), max_concurrency=1)
        bind_contextvars(trace="outer", request_id="outer-request")

        result = await orchestrator.dispatch(
            "analyzer",
            "Analyze alert",
            {},
            parent_agent_id="coordinator",
        )

        runtime_context = factory.runtimes[0].log_contexts[0]
        self.assertEqual(runtime_context["task_id"], result.task_id)
        self.assertEqual(runtime_context["agent_id"], "analyzer")
        self.assertEqual(runtime_context["parent_agent_id"], "coordinator")
        self.assertEqual(runtime_context["trace"], "outer")
        self.assertEqual(runtime_context["request_id"], "outer-request")
        self.assertEqual(
            get_contextvars(),
            {"trace": "outer", "request_id": "outer-request"},
        )

    async def test_dispatch_binds_explicit_request_id_and_restores_outer_value(self):
        factory = RecordingFactory(RecordingRuntime)
        orchestrator = AgentOrchestrator(factory, IdGenerator(), max_concurrency=1)
        bind_contextvars(request_id="outer-request")

        await orchestrator.dispatch(
            "analyzer", "Analyze alert", {}, request_id="task-request"
        )

        self.assertEqual(
            factory.runtimes[0].log_contexts[0]["request_id"], "task-request"
        )
        self.assertEqual(get_contextvars(), {"request_id": "outer-request"})

    async def test_dispatch_rejects_mismatched_result_task_id(self):
        factory = RecordingFactory(
            lambda name: RecordingRuntime(name, task_id="wrong-task")
        )
        orchestrator = AgentOrchestrator(factory, IdGenerator(), max_concurrency=1)

        with self.assertRaises(AgentResultIdentityError) as caught:
            await orchestrator.dispatch("analyzer", "Analyze alert", {})

        self.assertEqual(caught.exception.agent_name, "analyzer")
        self.assertEqual(caught.exception.actual_task_id, "wrong-task")
        self.assertIsInstance(caught.exception, AppException)
        self.assertIs(
            caught.exception.response_code,
            ResponseCode.AGENT_RESULT_IDENTITY_MISMATCH,
        )
        self.assertEqual(caught.exception.response_code.code, 110003)
        self.assertIsNone(caught.exception.data)

    async def test_dispatch_rejects_mismatched_result_agent_name(self):
        factory = RecordingFactory(lambda name: RecordingRuntime("reporter"))
        orchestrator = AgentOrchestrator(factory, IdGenerator(), max_concurrency=1)

        with self.assertRaises(AgentResultIdentityError) as caught:
            await orchestrator.dispatch("analyzer", "Analyze alert", {})

        self.assertEqual(caught.exception.agent_name, "analyzer")
        self.assertEqual(caught.exception.actual_agent_name, "reporter")

    async def test_factory_error_releases_semaphore_and_restores_context(self):
        factory = FailOnceFactory(fail_create=True)
        orchestrator = AgentOrchestrator(factory, IdGenerator(), max_concurrency=1)
        bind_contextvars(request_id="outer-request")

        with self.assertRaisesRegex(RuntimeError, "factory failed"):
            await orchestrator.dispatch("analyzer", "Fail", {})

        self.assertEqual(get_contextvars(), {"request_id": "outer-request"})
        result = await asyncio.wait_for(
            orchestrator.dispatch("analyzer", "Retry", {}), timeout=1
        )
        self.assertEqual(result.agent_name, "analyzer")

    async def test_runtime_error_releases_semaphore_and_restores_context(self):
        factory = FailOnceFactory(fail_run=True)
        orchestrator = AgentOrchestrator(factory, IdGenerator(), max_concurrency=1)
        bind_contextvars(request_id="outer-request")

        with self.assertRaisesRegex(RuntimeError, "runtime failed"):
            await orchestrator.dispatch("analyzer", "Fail", {})

        self.assertEqual(get_contextvars(), {"request_id": "outer-request"})
        result = await asyncio.wait_for(
            orchestrator.dispatch("analyzer", "Retry", {}), timeout=1
        )
        self.assertEqual(result.agent_name, "analyzer")

    async def test_cancelling_running_dispatch_releases_semaphore_and_context(self):
        gate = asyncio.Event()
        activity = {"active": 0, "maximum": 0, "started": 0}
        factory = RecordingFactory(
            lambda name: RecordingRuntime(name, gate=gate, activity=activity)
        )
        orchestrator = AgentOrchestrator(factory, IdGenerator(), max_concurrency=1)
        pending = asyncio.create_task(
            orchestrator.dispatch("analyzer", "Cancel", {}, request_id="task-request")
        )
        while activity["started"] < 1:
            await asyncio.sleep(0)

        pending.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await pending

        self.assertEqual(activity["active"], 0)
        self.assertEqual(get_contextvars(), {})
        gate.set()
        result = await asyncio.wait_for(
            orchestrator.dispatch("analyzer", "Retry", {}), timeout=1
        )
        self.assertEqual(result.agent_name, "analyzer")

    async def test_cancelling_waiting_dispatch_does_not_consume_next_permit(self):
        gate = asyncio.Event()
        activity = {"active": 0, "maximum": 0, "started": 0}
        factory = RecordingFactory(
            lambda name: RecordingRuntime(name, gate=gate, activity=activity)
        )
        orchestrator = AgentOrchestrator(factory, IdGenerator(), max_concurrency=1)
        running = asyncio.create_task(orchestrator.dispatch("analyzer", "Run", {}))
        while activity["started"] < 1:
            await asyncio.sleep(0)
        waiting = asyncio.create_task(orchestrator.dispatch("analyzer", "Wait", {}))
        await asyncio.sleep(0)

        waiting.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await waiting
        self.assertEqual(len(factory.created_names), 1)

        gate.set()
        await running
        result = await asyncio.wait_for(
            orchestrator.dispatch("analyzer", "Next", {}), timeout=1
        )
        self.assertEqual(result.agent_name, "analyzer")


if __name__ == "__main__":
    unittest.main()
