# Agent and Capability Registry Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add typed registries and assembly/orchestration boundaries for pre-registered AgentScope agents, local Tools, MCP servers, and Skills without requiring a concrete model configuration.

**Architecture:** Each capability module owns its model and registry. `AgentFactory` resolves an immutable `AgentSpec` against those registries and delegates actual AgentScope construction through an injected builder; `AgentOrchestrator` enforces pre-registration, creates task IDs, limits concurrency, and emits ordered execution events. Empty registries are valid so the Web application starts without model credentials.

**Tech Stack:** Python 3.12, Pydantic 2, AgentScope 2.x boundary, asyncio, structlog contextvars, unittest.

## Global Constraints

- Complete `2026-08-11-foundation-web-config-plan.md` first.
- Do not add dependencies or invoke a real model in tests.
- Subagents are pre-registered only; runtime dynamic creation is out of scope.
- Agent, Tool, MCP, and Skill names are unique and missing references fail explicitly.
- `AgentSpec`, `AgentTask`, `AgentResult`, and `AgentEvent` are immutable Pydantic models.
- Key classes/functions and non-obvious orchestration steps use rational Chinese comments.

## File Map

- `src/python_base/tools/models.py`, `registry.py`: local callable definitions and lookup.
- `src/python_base/mcp/models.py`, `registry.py`: MCP endpoint definitions and lookup.
- `src/python_base/skills/models.py`, `registry.py`: high-level skill definitions and references.
- `src/python_base/agents/models.py`: immutable specs, task/result, ordered events, runtime protocols.
- `src/python_base/agents/registry.py`: pre-registered Agent specs.
- `src/python_base/agents/factory.py`: capability resolution and injected AgentScope builder boundary.
- `src/python_base/agents/orchestrator.py`: concurrency, IDs, context propagation, execution.

---

### Task 1: Local Tool Models and Registry

**Files:**
- Create: `src/python_base/tools/__init__.py`
- Create: `src/python_base/tools/models.py`
- Create: `src/python_base/tools/registry.py`
- Create: `tests/tools/test_registry.py`

**Interfaces:**
- Produces: `ToolSpec(name, description, input_model, handler)`.
- Produces: `ToolRegistry.register(spec)`, `get(name)`, `resolve(names)`.

- [ ] **Step 1: Write failing registry tests**

```python
class ToolRegistryTest(unittest.TestCase):
    def test_register_and_resolve_preserves_requested_order(self):
        registry = ToolRegistry()
        registry.register(make_tool("search"))
        registry.register(make_tool("read"))
        self.assertEqual([item.name for item in registry.resolve(("read", "search"))], ["read", "search"])

    def test_duplicate_name_fails(self):
        registry = ToolRegistry()
        registry.register(make_tool("search"))
        with self.assertRaises(AppException):
            registry.register(make_tool("search"))
```

- [ ] **Step 2: Verify failure**

Run: `poetry run python -m unittest tests.tools.test_registry -v`

Expected: FAIL because Tools do not exist.

- [ ] **Step 3: Implement ToolSpec and ToolRegistry**

```python
@dataclass(frozen=True, slots=True)
class ToolSpec:
    """描述可注册到 Agent 的本地 Python 工具。"""
    name: str
    description: str
    input_model: type[BaseModel]
    handler: Callable[..., Awaitable[Any]]

class ToolRegistry:
    """按唯一名称注册并解析本地工具。"""

    def register(self, spec: ToolSpec) -> None:
        if spec.name in self._items:
            raise AppException(ResponseCode.TOOL_ALREADY_REGISTERED)
        self._items[spec.name] = spec

    def get(self, name: str) -> ToolSpec:
        try:
            return self._items[name]
        except KeyError as error:
            raise AppException(ResponseCode.TOOL_NOT_FOUND, data={"name": name}) from error
```

Add `TOOL_ALREADY_REGISTERED = (113002, "tool already registered")` to `ResponseCode`. Implement `resolve` by calling `get` in input order.

- [ ] **Step 4: Run tests and commit**

Run: `poetry run python -m unittest tests.tools.test_registry -v`

Expected: PASS.

```bash
git add src/python_base/tools src/python_base/common/codes.py tests/tools
git commit -m "feat(tools): 增加本地工具注册仓库"
```

### Task 2: MCP and Skill Registries

**Files:**
- Create: `src/python_base/mcp/__init__.py`
- Create: `src/python_base/mcp/models.py`
- Create: `src/python_base/mcp/registry.py`
- Create: `src/python_base/skills/__init__.py`
- Create: `src/python_base/skills/models.py`
- Create: `src/python_base/skills/registry.py`
- Create: `tests/mcp/test_registry.py`
- Create: `tests/skills/test_registry.py`

**Interfaces:**
- Produces: `MCPServerSpec(name, endpoint, enabled=True)` and `MCPRegistry`.
- Produces: `SkillSpec(name, description, instructions, tool_names, mcp_names)` and `SkillRegistry`.

- [ ] **Step 1: Write failing uniqueness and lookup tests**

Use `unittest.TestCase` to verify register/get/resolve order, duplicate response codes `111002` and `112002`, missing response codes `111001` and `112001`, and frozen Pydantic models.

- [ ] **Step 2: Verify failure**

Run: `poetry run python -m unittest tests.mcp.test_registry tests.skills.test_registry -v`

Expected: FAIL because the modules are missing.

- [ ] **Step 3: Implement immutable specs and registries**

```python
class MCPServerSpec(BaseModel):
    model_config = ConfigDict(frozen=True)
    name: str = Field(min_length=1, pattern=r"^[a-z][a-z0-9_-]*$")
    endpoint: str
    enabled: bool = True

class SkillSpec(BaseModel):
    model_config = ConfigDict(frozen=True)
    name: str = Field(min_length=1, pattern=r"^[a-z][a-z0-9_-]*$")
    description: str
    instructions: str
    tool_names: tuple[str, ...] = ()
    mcp_names: tuple[str, ...] = ()
```

Implement explicit `MCPRegistry` and `SkillRegistry` classes with the same public methods as `ToolRegistry`; do not introduce inheritance solely to share a few lines.

- [ ] **Step 4: Run tests and commit**

Run: `poetry run python -m unittest tests.mcp.test_registry tests.skills.test_registry -v`

Expected: PASS.

```bash
git add src/python_base/mcp src/python_base/skills src/python_base/common/codes.py tests/mcp tests/skills
git commit -m "feat(agent): 增加 MCP 与 Skill 注册仓库"
```

### Task 3: Agent Contracts and Registry

**Files:**
- Create: `src/python_base/agents/__init__.py`
- Create: `src/python_base/agents/models.py`
- Create: `src/python_base/agents/registry.py`
- Create: `tests/agents/test_registry.py`

**Interfaces:**
- Produces: `AgentSpec`, `AgentTask`, `AgentResult`, `AgentEvent`.
- Produces: `AgentEventHandler = Callable[[AgentEvent], Awaitable[None]]`.
- Produces: `AgentRuntime.run(task, event_handler=None) -> AgentResult` protocol.
- Produces: `AgentRegistry.register/get/resolve`.

- [ ] **Step 1: Write failing contract and registry tests**

```python
class AgentRegistryTest(unittest.TestCase):
    def test_spec_is_frozen_and_keeps_capability_names(self):
        spec = AgentSpec(
            name="analyzer", description="Analyze alerts", system_prompt="Analyze safely",
            model_ref="primary", tool_names=("search",), mcp_names=("ops",), skill_names=("triage",),
        )
        self.assertEqual(spec.tool_names, ("search",))
        with self.assertRaises(ValidationError):
            spec.name = "changed"
```

Also test duplicate `110002`, missing `110001`, event ordering field, and result status validation.

- [ ] **Step 2: Verify failure**

Run: `poetry run python -m unittest tests.agents.test_registry -v`

Expected: FAIL because Agent contracts are missing.

- [ ] **Step 3: Implement immutable Agent contracts**

```python
class AgentEvent(BaseModel):
    model_config = ConfigDict(frozen=True)
    sequence: int = Field(ge=0)
    kind: Literal["system", "user", "assistant", "tool", "mcp", "error"]
    role: str
    agent_id: str
    parent_agent_id: str | None = None
    content: Any
    created_at: datetime = Field(default_factory=lambda: datetime.now(UTC))

class AgentTask(BaseModel):
    model_config = ConfigDict(frozen=True)
    task_id: str
    request_id: str | None = None
    goal: str
    context: dict[str, Any] = Field(default_factory=dict)
    parent_agent_id: str | None = None

class AgentResult(BaseModel):
    model_config = ConfigDict(frozen=True)
    task_id: str
    agent_name: str
    parent_agent_id: str | None = None
    status: Literal["success", "failed"]
    content: Any = None
    error: str | None = None
```

Define `AgentSpec` with all capability-name tuples and `AgentRuntime` as a runtime-checkable Protocol. Implement `AgentRegistry` with explicit errors.

- [ ] **Step 4: Run tests and commit**

Run: `poetry run python -m unittest tests.agents.test_registry -v`

Expected: PASS.

```bash
git add src/python_base/agents src/python_base/common/codes.py tests/agents
git commit -m "feat(agent): 增加 Agent 契约与注册仓库"
```

### Task 4: Agent Factory Capability Resolution

**Files:**
- Create: `src/python_base/agents/factory.py`
- Create: `tests/agents/test_factory.py`

**Interfaces:**
- Consumes: four registries and `AgentBuilder`.
- Produces: `ResolvedCapabilities(tools, mcps, skills)`.
- Produces: `AgentFactory.create(name: str) -> AgentRuntime`.

- [ ] **Step 1: Write failing resolution tests**

Create a fake async runtime and a recording builder. Verify the factory resolves names in `AgentSpec` order, invokes the builder once, caches no mutable runtime implicitly, and fails before builder invocation when any reference is missing.

- [ ] **Step 2: Verify failure**

Run: `poetry run python -m unittest tests.agents.test_factory -v`

Expected: FAIL because `AgentFactory` is missing.

- [ ] **Step 3: Implement the injected AgentScope builder boundary**

```python
@dataclass(frozen=True, slots=True)
class ResolvedCapabilities:
    tools: tuple[ToolSpec, ...]
    mcps: tuple[MCPServerSpec, ...]
    skills: tuple[SkillSpec, ...]

class AgentBuilder(Protocol):
    """把已校验定义转换为 AgentScope 运行时适配器。"""
    def __call__(self, spec: AgentSpec, capabilities: ResolvedCapabilities) -> AgentRuntime: ...

class AgentFactory:
    def create(self, name: str) -> AgentRuntime:
        spec = self._agents.get(name)
        capabilities = ResolvedCapabilities(
            tools=tuple(self._tools.resolve(spec.tool_names)),
            mcps=tuple(self._mcps.resolve(spec.mcp_names)),
            skills=tuple(self._skills.resolve(spec.skill_names)),
        )
        return self._builder(spec, capabilities)
```

The concrete builder that selects an AgentScope model remains outside this skeleton because no model provider is configured. The protocol is the only extension point; do not return raw AgentScope objects to Service/API code.

- [ ] **Step 4: Run tests and commit**

Run: `poetry run python -m unittest tests.agents.test_factory -v`

Expected: PASS using only fakes.

```bash
git add src/python_base/agents/factory.py tests/agents/test_factory.py
git commit -m "feat(agent): 增加 Agent 能力组装工厂"
```

### Task 5: Agent Orchestrator and Verification

**Files:**
- Create: `src/python_base/agents/orchestrator.py`
- Create: `tests/agents/test_orchestrator.py`

**Interfaces:**
- Consumes: `AgentFactory`, `IdGenerator`, configured `max_concurrency`.
- Produces: `dispatch(agent_name, goal, context, request_id=None, parent_agent_id=None, event_handler=None) -> AgentResult`.

- [ ] **Step 1: Write failing orchestration tests**

Use `IsolatedAsyncioTestCase` and a blocking fake runtime to verify UUID task creation, request/parent context propagation, event handler forwarding, AgentResult task identity, and that active runtime calls never exceed `max_concurrency`.

- [ ] **Step 2: Verify failure**

Run: `poetry run python -m unittest tests.agents.test_orchestrator -v`

Expected: FAIL because the orchestrator is missing.

- [ ] **Step 3: Implement orchestration**

```python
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
        task_id=self._ids.new(), request_id=request_id, goal=goal,
        context=context, parent_agent_id=parent_agent_id,
    )
    runtime = self._factory.create(agent_name)
    async with self._semaphore:
        # 获取并发许可后再运行 Agent，避免排队任务提前占用模型连接。
        with bound_contextvars(task_id=task.task_id, agent_id=agent_name, parent_agent_id=parent_agent_id):
            return await runtime.run(task, event_handler)
```

Validate that returned `task_id` and `agent_name` match the requested execution; mismatches raise an Agent module exception rather than silently rewriting results.

- [ ] **Step 4: Run Agent subsystem and full-suite verification**

Run:

```bash
poetry run python -m unittest tests.tools tests.mcp tests.skills tests.agents -v
poetry run python -m unittest discover -s tests
poetry run python -m compileall src
```

Expected: all commands pass without model or network calls.

- [ ] **Step 5: Commit**

```bash
git add src/python_base/agents/orchestrator.py tests/agents/test_orchestrator.py
git commit -m "feat(agent): 增加预注册 Agent 编排器"
```
