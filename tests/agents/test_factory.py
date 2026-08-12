import unittest
from dataclasses import FrozenInstanceError

from pydantic import BaseModel

from python_base.agents.factory import AgentFactory, ResolvedCapabilities
from python_base.agents.models import (
    AgentEventHandler,
    AgentResult,
    AgentRuntime,
    AgentSpec,
    AgentTask,
)
from python_base.agents.registry import AgentRegistry
from python_base.common.exceptions import AppException
from python_base.mcp.models import MCPServerSpec
from python_base.mcp.registry import MCPRegistry
from python_base.skills.models import SkillSpec
from python_base.skills.registry import SkillRegistry
from python_base.tools.models import ToolSpec
from python_base.tools.registry import ToolRegistry


class EmptyInput(BaseModel):
    pass


async def fake_tool_handler() -> None:
    pass


class FakeRuntime:
    def __init__(self, agent_name: str) -> None:
        self.agent_name = agent_name

    async def run(
        self,
        task: AgentTask,
        event_handler: AgentEventHandler | None = None,
    ) -> AgentResult:
        return AgentResult(
            task_id=task.task_id,
            agent_name=self.agent_name,
            status="success",
        )


class RecordingBuilder:
    def __init__(self) -> None:
        self.calls: list[tuple[AgentSpec, ResolvedCapabilities]] = []

    def __call__(
        self,
        spec: AgentSpec,
        capabilities: ResolvedCapabilities,
    ) -> AgentRuntime:
        self.calls.append((spec, capabilities))
        return FakeRuntime(spec.name)


def make_agent(
    *,
    tool_names: tuple[str, ...] = ("lookup", "summarize"),
    mcp_names: tuple[str, ...] = ("search", "storage"),
    skill_names: tuple[str, ...] = ("analyze", "report"),
) -> AgentSpec:
    return AgentSpec(
        name="coordinator",
        description="Coordinate a task",
        system_prompt="Coordinate safely",
        model_ref="primary",
        tool_names=tool_names,
        mcp_names=mcp_names,
        skill_names=skill_names,
    )


def make_factory(
    spec: AgentSpec,
    builder: RecordingBuilder,
    *,
    analyze_tool_names: tuple[str, ...] = ("summarize", "extract"),
    analyze_mcp_names: tuple[str, ...] = ("storage", "metrics"),
) -> AgentFactory:
    agents = AgentRegistry()
    agents.register(spec)

    tools = ToolRegistry()
    tools.register(
        ToolSpec("summarize", "Summarize", EmptyInput, fake_tool_handler)
    )
    tools.register(ToolSpec("lookup", "Look up", EmptyInput, fake_tool_handler))
    tools.register(ToolSpec("extract", "Extract", EmptyInput, fake_tool_handler))
    tools.register(ToolSpec("publish", "Publish", EmptyInput, fake_tool_handler))

    mcps = MCPRegistry()
    mcps.register(MCPServerSpec(name="storage", endpoint="memory://storage"))
    mcps.register(MCPServerSpec(name="search", endpoint="memory://search"))
    mcps.register(MCPServerSpec(name="metrics", endpoint="memory://metrics"))
    mcps.register(MCPServerSpec(name="archive", endpoint="memory://archive"))

    skills = SkillRegistry()
    skills.register(
        SkillSpec(
            name="report",
            description="Report",
            instructions="Report",
            tool_names=("extract", "publish"),
            mcp_names=("metrics", "archive"),
        )
    )
    skills.register(
        SkillSpec(
            name="analyze",
            description="Analyze",
            instructions="Analyze",
            tool_names=analyze_tool_names,
            mcp_names=analyze_mcp_names,
        )
    )

    return AgentFactory(agents, tools, mcps, skills, builder)


class ResolvedCapabilitiesTest(unittest.TestCase):
    def test_is_frozen_and_stores_immutable_sequences(self):
        builder = RecordingBuilder()
        factory = make_factory(make_agent(), builder)

        factory.create("coordinator")
        capabilities = builder.calls[0][1]

        self.assertIsInstance(capabilities.tools, tuple)
        self.assertIsInstance(capabilities.mcps, tuple)
        self.assertIsInstance(capabilities.skills, tuple)
        with self.assertRaises(FrozenInstanceError):
            capabilities.tools = ()


class AgentFactoryTest(unittest.TestCase):
    def test_create_resolves_direct_then_skill_capabilities_with_first_seen_dedup(self):
        spec = make_agent()
        builder = RecordingBuilder()
        factory = make_factory(spec, builder)

        runtime = factory.create("coordinator")

        self.assertIsInstance(runtime, AgentRuntime)
        self.assertEqual(len(builder.calls), 1)
        built_spec, capabilities = builder.calls[0]
        self.assertIs(built_spec, spec)
        self.assertEqual(
            tuple(item.name for item in capabilities.tools),
            ("lookup", "summarize", "extract", "publish"),
        )
        self.assertEqual(
            tuple(item.name for item in capabilities.mcps),
            ("search", "storage", "metrics", "archive"),
        )
        self.assertEqual(
            tuple(item.name for item in capabilities.skills),
            ("analyze", "report"),
        )

    def test_missing_capability_fails_before_builder_invocation(self):
        missing_references = (
            {"tool_names": ("missing",)},
            {"mcp_names": ("missing",)},
            {"skill_names": ("missing",)},
        )

        for references in missing_references:
            with self.subTest(references=references):
                builder = RecordingBuilder()
                factory = make_factory(make_agent(**references), builder)

                with self.assertRaises(AppException):
                    factory.create("coordinator")

                self.assertEqual(builder.calls, [])

    def test_missing_skill_capability_fails_before_builder_invocation(self):
        missing_references = (
            {"analyze_tool_names": ("missing",)},
            {"analyze_mcp_names": ("missing",)},
        )

        for references in missing_references:
            with self.subTest(references=references):
                builder = RecordingBuilder()
                factory = make_factory(make_agent(), builder, **references)

                with self.assertRaises(AppException):
                    factory.create("coordinator")

                self.assertEqual(builder.calls, [])

    def test_create_builds_a_fresh_runtime_on_every_call(self):
        builder = RecordingBuilder()
        factory = make_factory(make_agent(), builder)

        first = factory.create("coordinator")
        second = factory.create("coordinator")

        self.assertEqual(len(builder.calls), 2)
        self.assertIsNot(first, second)
        self.assertIsNot(builder.calls[0][1], builder.calls[1][1])


if __name__ == "__main__":
    unittest.main()
