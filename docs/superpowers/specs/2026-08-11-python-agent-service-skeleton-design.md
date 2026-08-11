# Python Agent Web 服务骨架设计

## 目标

为 Python 3.12 项目建立一个可启动、可测试、可扩展的 Agent Web 服务骨架。项目使用 Poetry，并且只使用 `pyproject.toml` 已声明的依赖，不增加或安装新依赖。

骨架需要满足以下要求：

- 使用 FastAPI 提供 Web 服务。
- 明确区分 Router、API 和 Service 三层。
- 使用 class 封装配置、资源生命周期、Agent 组装和注册表等有状态行为。
- 提供 Redis、MySQL、SQLite 和结构化日志的进程级全局实例。
- 从 CLI、环境变量和 YAML 文件读取配置。
- 为 AgentScope、预注册 Subagent、MCP、Skills 和本地 Tools 提供可扩展边界。
- 所有应用生成的 JSON 响应使用统一响应体，HTTP 状态码固定为 `200`。

## 非目标

本次不实现具体业务 Agent、模型调用、动态 Subagent、记忆系统、任务持久化、审批流、沙箱、重试策略、文件流、SSE 或 WebSocket。Redis 和数据库不会在应用启动时主动连接或执行健康探测。

## 项目结构

包名和目录名采用 Python 小写命名惯例。由于 `global` 是 Python 关键字，全局资源包命名为 `global_`。

```text
src/python_base/
├── __init__.py
├── main.py                    # 应用工厂和 FastAPI 实例
├── cli.py                     # CLI 启动入口
├── common/
│   ├── codes.py               # 六位业务响应码
│   └── exceptions.py          # 项目异常基类及通用异常
├── config/
│   ├── models.py              # 嵌套配置类
│   └── loader.py              # 多来源配置加载
├── global_/
│   ├── ids.py                 # UUID4 ID 生成器
│   ├── logging.py             # structlog 配置和全局 log
│   └── resources.py           # Redis/数据库资源管理
├── router/
│   ├── root.py                # 根路由装配
│   └── health.py              # 健康路由声明
├── api/
│   ├── response.py            # ApiResponse 泛型响应体
│   ├── handlers.py            # 全局异常处理器
│   ├── middleware.py          # 请求上下文中间件
│   └── health.py              # 健康 DTO 和 API 编排
├── service/
│   └── health.py              # 健康检查业务逻辑
├── agents/
│   ├── models.py              # AgentSpec/Task/Result
│   ├── registry.py            # AgentRegistry
│   ├── factory.py             # AgentFactory
│   └── orchestrator.py        # AgentOrchestrator
├── mcp/
│   ├── models.py
│   └── registry.py            # MCPRegistry
├── skills/
│   ├── models.py
│   └── registry.py            # SkillRegistry
└── tools/
    ├── models.py
    └── registry.py            # ToolRegistry
```

测试目录按对应模块组织，不引入额外测试框架。

## Python 封装原则

class 只用于封装状态、约束或生命周期，不把无状态逻辑强行包装成类。

- 配置模型继承 `BaseSettings` 或 `BaseModel`，`SettingsLoader` 负责配置来源组合。
- `RedisManager` 封装客户端的延迟创建、访问和关闭。
- MySQL 和 SQLite 使用同一个 `AsyncDatabase` 类的两个命名实例，避免复制相同行为。
- `ApplicationResources` 聚合资源并统一关闭，模块级只暴露一个 `resources` 实例。
- `LoggingManager` 负责配置日志和上下文，全局暴露 `log: BoundLogger`。
- Agent、MCP、Skill 和 Tool 使用各自的 Registry 类封装注册状态和唯一性约束。
- `AgentSpec`、`AgentTask` 和 `AgentResult` 使用不可变 Pydantic 模型表达边界数据。
- 应用工厂和路由装配保持为普通函数。

不采用深继承、抽象工厂或隐藏式 service locator。

## 中文注释规范

关键类、关键函数和不直观的关键步骤必须提供准确、简洁的中文注释，帮助维护者在不阅读全部实现的情况下理解职责和设计原因。

- 关键公开类使用中文 docstring 说明类的职责、生命周期和主要依赖。
- 关键公开函数和方法使用中文 docstring 说明用途；当参数、返回值或异常语义不直观时，一并说明。
- 配置来源合并、延迟初始化、资源关闭、异常到响应码映射、日志上下文绑定与清理、Agent 能力解析和 Subagent 委派等关键步骤使用中文行内注释解释设计原因或约束。
- 注释重点说明“为什么这样做”和边界条件，不逐行翻译代码，不为简单赋值、明显分支或自解释代码添加冗余注释。
- 技术标识符、API 名称和协议名称保留英文原文，中文注释应与实现同步更新，不保留失效描述。

示例：

```python
class AgentOrchestrator:
    """负责向预注册 Agent 委派任务，并维护父子任务的链路上下文。"""

    async def dispatch(self, agent_name: str, task: AgentTask) -> AgentResult:
        """调用指定 Agent，并将内部执行结果转换为稳定的领域结果。"""
        # 在获取并发许可后再创建执行任务，避免排队任务提前占用模型连接。
        ...
```

## 配置设计

配置由以下嵌套类组成：

- `AppSettings`：服务名、版本和运行环境。
- `ServerSettings`：监听地址、端口和 Uvicorn 参数。
- `LoggingSettings`：日志级别和渲染模式。
- `RedisSettings`：启用状态和连接 URL。
- `DatabaseSettings`：MySQL、SQLite URL 及连接池参数。
- `AgentSettings`：模型配置引用、执行超时和最大并发数。

`SettingsLoader` 只加载一次配置，覆盖优先级固定为：

```text
CLI > 环境变量 > YAML > 代码默认值
```

具体约定：

- 默认 YAML 文件为项目根目录 `config.yaml`。
- `--config-file` 可指定其他 YAML 文件。
- `PYTHON_BASE_CONFIG_FILE` 可通过环境变量指定 YAML 文件。
- 普通环境变量使用 `PYTHON_BASE_` 前缀和 `__` 嵌套分隔符，例如 `PYTHON_BASE_REDIS__URL`。
- CLI 使用对应长参数覆盖最终配置。
- 密码、Token 和含凭证的连接 URL 使用 `SecretStr`，不得出现在配置摘要、异常文本或日志中。
- Redis 和 MySQL 默认禁用；SQLite 提供本地默认 URL。
- 配置不完整或资源未启用时明确报错，不隐式切换到其他资源。

配置文件路径先由 CLI 和环境变量确定，再加载 YAML 并执行完整来源合并。

## 全局资源与生命周期

“全局单例”指每个 Python 进程内的单例；多个 Uvicorn worker 各自拥有独立实例。

- `IdGenerator` 使用标准库 `uuid.uuid4()` 生成请求和任务 ID。
- `RedisManager` 使用 `redis.asyncio` 创建客户端。
- `AsyncDatabase` 使用 SQLAlchemy `create_async_engine`。MySQL 使用 `asyncmy` 驱动，SQLite 使用 `aiosqlite` 驱动。
- 延迟初始化由异步锁保护，确保同一事件循环中的并发首次访问只创建一个实例。
- FastAPI lifespan 关闭阶段只释放已经创建的客户端和引擎。
- `close()` 必须幂等；批量资源管理支持异步上下文管理协议。
- 应用启动不主动连接 Redis、MySQL 或 SQLite。

Service 通过构造器获得需要的资源对象。`resources` 负责实例和生命周期，不允许业务代码把它当作隐藏依赖容器任意查找 Service。

## Web 分层与数据流

应用工厂按以下顺序组装：

```text
Settings → Logging/Resources → Services → APIs → Router → FastAPI
```

职责如下：

- Router 声明 URL、HTTP 方法和响应模型，并把调用交给 API 对象。
- API 定义 Pydantic 请求/响应 DTO，转换 Web 输入和领域输入，调用 Service 并包装输出。
- Service 实现与 FastAPI 无关的业务逻辑，可被 Web、CLI 或 Agent 复用。

对象使用构造器显式传递依赖，例如 `HealthAPI(HealthService(...))`。初始骨架提供 `GET /health`，返回服务名、版本和运行状态，不探测外部资源。以后如有需要，单独增加 readiness 接口。

## 统一响应协议

所有应用实际生成的 JSON 响应都返回 HTTP `200`，响应体顶层固定为：

```json
{
  "code": 100000,
  "data": {},
  "message": "success"
}
```

`ApiResponse[T]` 是泛型 Pydantic 模型，确保 `data` 的具体类型进入 OpenAPI 文档。它提供 `success(data)` 和 `failure(response_code, data, message)` 工厂方法。

业务码是六位整数，格式为 `1MMEEE`：

- `MM` 是两位模块号。
- `EEE` 是模块内编号，从 `000` 开始。
- `100000` 是全局唯一成功码。
- `100999` 是无法归类的通用错误码，也是未知异常的统一对外响应码。

初始模块分配：

| 模块 | 范围 | 用途 |
| --- | --- | --- |
| 公共 | `100000-100999` | 成功、协议错误和通用错误 |
| 配置 | `101000-101999` | 配置加载和校验 |
| 基础资源 | `102000-102999` | Redis 和数据库资源 |
| Agent | `110000-110999` | Agent 注册、组装和执行 |
| MCP | `111000-111999` | MCP 注册与解析 |
| Skills | `112000-112999` | Skill 注册与解析 |
| Tools | `113000-113999` | 本地 Tool 注册与解析 |

初始公共响应码：

- `100000`：成功。
- `100001`：请求参数校验失败。
- `100002`：路由不存在。
- `100003`：请求方法不允许。
- `100999`：通用内部错误。

`ResponseCode` 枚举集中保存整数码和默认消息。业务代码不得散落裸响应码。

全局异常处理器覆盖项目异常、`RequestValidationError`、`StarletteHTTPException` 和未知异常。已知异常映射到对应业务码；未知异常记录完整堆栈，对外只返回 `100999`、安全消息和 `request_id`：

```json
{
  "code": 100999,
  "data": {
    "request_id": "<uuid4>"
  },
  "message": "internal server error"
}
```

反向代理错误、进程启动失败、进程崩溃和客户端断连不是应用生成的响应，无法由该协议保证 HTTP `200`。文件流、SSE 和 WebSocket 不属于 JSON 响应，未来必须作为协议例外单独设计。

## 结构化日志与链路上下文

`LoggingManager.configure(settings)` 统一配置标准库 `logging`、Uvicorn 和 `structlog`：

- 开发环境使用可读的彩色控制台渲染器。
- 生产环境使用单行 JSON 渲染器。
- 配置方法可重复调用，不重复添加 handler。

公共字段为：

```text
timestamp, level, event, service, environment,
request_id, task_id, agent_id, parent_agent_id
```

Web 中间件读取 `X-Request-ID`。只有能解析为合法 UUID 的值才会沿用；缺失或非法时使用 `IdGenerator` 生成 UUID4。响应回传 `X-Request-ID`，请求结束后清理 `structlog.contextvars`，避免上下文泄漏。

Agent 委派沿用 `request_id`，生成新的 `task_id`，并绑定父子 Agent 标识。ID 用于关联，UTC `timestamp` 用于排序。

日志事件使用稳定事件名和结构化字段，例如：

```python
log.info("agent_task_started", task_type=task.type)
```

日志不得包含密码、Token、完整数据库 URL 或完整任务输入。未知异常使用 `log.exception(...)` 记录结构化堆栈。

## Agent、Subagent 与能力注册

Subagent 采用预注册定义，不支持运行时动态创建。执行流程为：

```text
AgentSpec 注册 → AgentFactory 解析配置和能力 → AgentOrchestrator 委派 → AgentResult 返回
```

### Agent 契约

`AgentSpec` 至少包含名称、描述、系统提示词、模型配置引用、`tool_names`、`mcp_names` 和 `skill_names`。`AgentTask` 表达任务目标和必要上下文，`AgentResult` 表达执行状态、结果和安全错误信息。

`AgentRegistry` 在应用装配阶段注册定义：

- Agent 名称唯一，重复注册立即失败。
- 注册完成后，运行期按只读方式使用。
- 查找不存在的 Agent 抛出 `AgentNotFoundError`。

### 本地 Tools、MCP 与 Skills

- Tool 是本地 Python callable。`ToolRegistry` 注册唯一名称、描述、参数模型和 callable。
- MCP 表示通过 MCP 协议接入或暴露的远程能力。`MCPRegistry` 管理 MCP 定义。
- Skill 表示面向 Agent 的高层能力说明、提示词或工作流程。`SkillRegistry` 管理 Skill 定义，Skill 可引用 Tool 或 MCP。

重复注册和缺失引用必须明确失败，并使用各自模块的响应码。

### 组装与委派

`AgentFactory` 根据 `AgentSpec` 从 `ToolRegistry`、`MCPRegistry` 和 `SkillRegistry` 分别解析能力，再使用模型配置组装 AgentScope Agent。缺少模型配置或能力引用时，不创建残缺 Agent。

`AgentOrchestrator` 只允许按名称调用预注册 Agent。它负责：

- 创建 `task_id` 并传播 `request_id`。
- 绑定 `agent_id` 和 `parent_agent_id` 日志上下文。
- 按 `AgentSettings` 的最大并发数限制执行。
- 返回 `AgentResult`，不把 AgentScope 内部对象泄漏给 Web 或 Service。

初始注册表为空，不发起模型请求。没有模型密钥时，应用和健康接口仍能正常工作。

## 错误处理原则

- 配置、资源、注册表和 Agent 执行使用项目异常表达明确失败。
- API 层负责把项目异常转换为统一响应体。
- 参数校验错误返回 `100001`，未知路由返回 `100002`，方法不允许返回 `100003`。
- 未知异常返回 `100999`，并仅在服务端日志中保留堆栈。
- 不吞掉异常，不做静默降级，不向客户端泄露内部实现或敏感配置。

## 测试与验收

不增加测试依赖。使用标准库 `unittest` 和 `IsolatedAsyncioTestCase`，避免把 Poetry 锁文件中的间接依赖当作稳定接口。

测试覆盖：

- CLI、环境变量、YAML 和默认值的配置覆盖优先级。
- 嵌套环境变量解析，以及密码和连接 URL 的脱敏。
- Redis 和数据库的延迟初始化、单例复用与幂等关闭。
- `ApiResponse` 泛型响应和六位响应码约束。
- 健康接口、未知路由、校验异常和未知异常均返回 HTTP `200` 及统一响应体。
- UUID4 请求 ID 生成、合法上游 ID 沿用、非法 ID 替换和上下文清理。
- 日志开发/生产渲染模式和关键上下文字段。
- Agent、MCP、Skill、Tool 的重复注册和缺失查找。
- AgentFactory 的本地 Tool、MCP、Skill 引用解析。
- AgentOrchestrator 的任务 ID、父子上下文和并发边界。
- 关键类、函数和复杂流程具备符合规范的中文 docstring 或行内注释。

验收命令：

```bash
poetry check
poetry run python -m compileall src
poetry run python -m unittest discover -s tests
```

## 成功标准

- `poetry install` 不需要新增依赖即可安装项目。
- CLI、环境变量和 YAML 均可加载配置，并遵守既定优先级。
- 应用在未配置 Redis、MySQL 和模型密钥时仍可启动。
- `/health` 打通 Router、API、Service 三层并返回统一成功响应。
- 应用内 JSON 错误均以 HTTP `200` 和对应六位业务码返回。
- 资源只在首次使用时创建，并能在应用关闭时可靠释放。
- 日志可通过请求和 Agent 委派标识关联完整调用链。
- 预注册 Subagent 可以通过名称解析本地 Tools、MCP 和 Skills，而各模块保持独立可测试。
- 关键实现具备准确、非冗余且与代码一致的中文注释。
