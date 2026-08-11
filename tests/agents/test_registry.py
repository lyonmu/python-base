import inspect
import unittest
from datetime import UTC, datetime, timedelta, timezone

from pydantic import ValidationError

from python_base.agents.models import (
    AgentEvent,
    AgentEventHandler,
    AgentResult,
    AgentRuntime,
    AgentSpec,
    AgentTask,
)
from python_base.agents.registry import AgentRegistry
from python_base.common.codes import ResponseCode
from python_base.common.exceptions import AppException


def make_agent(name: str = "analyzer") -> AgentSpec:
    return AgentSpec(
        name=name,
        description="Analyze alerts",
        system_prompt="Analyze safely",
        model_ref="primary",
        tool_names=("search",),
        mcp_names=("ops",),
        skill_names=("triage",),
    )


class FakeRuntime:
    async def run(
        self,
        task: AgentTask,
        event_handler: AgentEventHandler | None = None,
    ) -> AgentResult:
        return AgentResult(
            task_id=task.task_id,
            agent_name="analyzer",
            status="success",
        )


class AgentContractTest(unittest.TestCase):
    def test_spec_is_frozen_and_keeps_capability_names(self):
        spec = make_agent()

        self.assertEqual(spec.tool_names, ("search",))
        self.assertEqual(spec.mcp_names, ("ops",))
        self.assertEqual(spec.skill_names, ("triage",))
        with self.assertRaises(ValidationError):
            spec.name = "changed"

    def test_task_is_frozen_and_has_independent_context(self):
        first = AgentTask(task_id="task-1", goal="Analyze")
        second = AgentTask(task_id="task-2", goal="Report")

        self.assertIsNot(first.context, second.context)
        with self.assertRaises(ValidationError):
            first.goal = "Changed"

    def test_event_has_ordering_fields_and_utc_timestamp(self):
        event = AgentEvent(
            sequence=0,
            kind="assistant",
            role="assistant",
            agent_id="analyzer",
            parent_agent_id="coordinator",
            content={"message": "done"},
        )

        self.assertEqual(event.sequence, 0)
        self.assertEqual(event.kind, "assistant")
        self.assertEqual(event.role, "assistant")
        self.assertEqual(event.agent_id, "analyzer")
        self.assertEqual(event.parent_agent_id, "coordinator")
        self.assertEqual(event.content, {"message": "done"})
        self.assertIs(event.created_at.tzinfo, UTC)
        with self.assertRaises(ValidationError):
            event.sequence = 1

    def test_event_rejects_negative_sequence_and_unknown_kind(self):
        values = {
            "sequence": 0,
            "kind": "assistant",
            "role": "assistant",
            "agent_id": "analyzer",
            "content": None,
        }

        with self.assertRaises(ValidationError):
            AgentEvent(**(values | {"sequence": -1}))
        with self.assertRaises(ValidationError):
            AgentEvent(**(values | {"kind": "unknown"}))

    def test_event_converts_aware_created_at_to_utc(self):
        event = AgentEvent(
            sequence=0,
            kind="assistant",
            role="assistant",
            agent_id="analyzer",
            content=None,
            created_at=datetime(
                2026,
                8,
                12,
                16,
                tzinfo=timezone(timedelta(hours=8)),
            ),
        )

        self.assertEqual(event.created_at, datetime(2026, 8, 12, 8, tzinfo=UTC))
        self.assertIs(event.created_at.tzinfo, UTC)

    def test_event_rejects_naive_created_at(self):
        with self.assertRaises(ValidationError):
            AgentEvent(
                sequence=0,
                kind="assistant",
                role="assistant",
                agent_id="analyzer",
                content=None,
                created_at=datetime(2026, 8, 12, 8),
            )

    def test_result_is_frozen_and_rejects_unknown_status(self):
        result = AgentResult(
            task_id="task-1",
            agent_name="analyzer",
            status="success",
        )

        with self.assertRaises(ValidationError):
            result.status = "failed"
        with self.assertRaises(ValidationError):
            AgentResult(
                task_id="task-1",
                agent_name="analyzer",
                status="running",
            )

    def test_runtime_protocol_is_runtime_checkable_with_explicit_run_signature(self):
        parameters = inspect.signature(AgentRuntime.run).parameters

        self.assertIsInstance(FakeRuntime(), AgentRuntime)
        self.assertEqual(tuple(parameters), ("self", "task", "event_handler"))
        self.assertIs(parameters["task"].annotation, AgentTask)
        self.assertIsNone(parameters["event_handler"].default)
        self.assertIs(
            inspect.signature(AgentRuntime.run).return_annotation,
            AgentResult,
        )


class AgentRegistryTest(unittest.TestCase):
    def test_register_get_and_resolve_preserve_requested_order(self):
        registry = AgentRegistry()
        analyzer = make_agent("analyzer")
        reporter = make_agent("reporter")
        registry.register(analyzer)
        registry.register(reporter)

        self.assertIs(registry.get("analyzer"), analyzer)
        self.assertEqual(
            [item.name for item in registry.resolve(("reporter", "analyzer"))],
            ["reporter", "analyzer"],
        )

    def test_duplicate_name_fails_with_explicit_code(self):
        registry = AgentRegistry()
        registry.register(make_agent())

        with self.assertRaises(AppException) as context:
            registry.register(make_agent())

        self.assertIs(
            context.exception.response_code,
            ResponseCode.AGENT_ALREADY_REGISTERED,
        )
        self.assertEqual(context.exception.response_code.code, 110002)

    def test_missing_name_fails_with_explicit_code_and_name(self):
        registry = AgentRegistry()

        with self.assertRaises(AppException) as context:
            registry.get("missing")

        self.assertIs(context.exception.response_code, ResponseCode.AGENT_NOT_FOUND)
        self.assertEqual(context.exception.response_code.code, 110001)
        self.assertEqual(context.exception.data, {"name": "missing"})


if __name__ == "__main__":
    unittest.main()
