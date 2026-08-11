from dataclasses import dataclass
from typing import Protocol

from python_base.agents.models import AgentRuntime, AgentSpec
from python_base.agents.registry import AgentRegistry
from python_base.mcp.models import MCPServerSpec
from python_base.mcp.registry import MCPRegistry
from python_base.skills.models import SkillSpec
from python_base.skills.registry import SkillRegistry
from python_base.tools.models import ToolSpec
from python_base.tools.registry import ToolRegistry


@dataclass(frozen=True, slots=True)
class ResolvedCapabilities:
    """保存按 Agent 定义顺序解析后的不可变能力集合。"""

    tools: tuple[ToolSpec, ...]
    mcps: tuple[MCPServerSpec, ...]
    skills: tuple[SkillSpec, ...]


class AgentBuilder(Protocol):
    """把已校验定义转换为 AgentScope 运行时适配器。"""

    def __call__(
        self,
        spec: AgentSpec,
        capabilities: ResolvedCapabilities,
    ) -> AgentRuntime: ...


class AgentFactory:
    """解析 Agent 能力并通过适配边界创建运行时。"""

    def __init__(
        self,
        agents: AgentRegistry,
        tools: ToolRegistry,
        mcps: MCPRegistry,
        skills: SkillRegistry,
        builder: AgentBuilder,
    ) -> None:
        self._agents = agents
        self._tools = tools
        self._mcps = mcps
        self._skills = skills
        self._builder = builder

    def create(self, name: str) -> AgentRuntime:
        spec = self._agents.get(name)
        capabilities = ResolvedCapabilities(
            tools=tuple(self._tools.resolve(spec.tool_names)),
            mcps=tuple(self._mcps.resolve(spec.mcp_names)),
            skills=tuple(self._skills.resolve(spec.skill_names)),
        )
        return self._builder(spec, capabilities)
