# Foundation Web and Configuration Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Build a runnable FastAPI/Uvicorn foundation with typed multi-source configuration, common resources, structured logging, unified responses, V1 routing, and health checks.

**Architecture:** `SettingsLoader` merges YAML, environment, and CLI values before constructing immutable settings. `common/` owns cross-layer codes, errors, IDs, logging, and lazy resources; FastAPI owns ASGI behavior while the project CLI alone starts Uvicorn. Router → API → Service remains one-way, with `/health` unversioned and business routers mounted under a configurable `/api/v1` prefix.

**Tech Stack:** Python 3.12, Poetry, Pydantic 2, pydantic-settings, FastAPI, Uvicorn, structlog, redis.asyncio, SQLAlchemy asyncio, unittest.

## Global Constraints

- Python version is `>=3.12`.
- Do not add or install dependencies beyond those already declared in `pyproject.toml`.
- Use only `common/`; do not create `global/` or `global_/`.
- All application-generated JSON responses use HTTP `200` and `{code, data, message}`.
- Business paths use lowercase plural resources under configurable `route_prefix` plus explicit `/v1`; `/health` remains unversioned.
- Key classes/functions require concise Chinese docstrings; non-obvious steps require Chinese comments explaining why.
- Tests use standard-library `unittest` and `IsolatedAsyncioTestCase`.

## File Map

- `src/python_base/config/models.py`: immutable nested settings and route-prefix validation.
- `src/python_base/config/loader.py`: YAML/environment/CLI precedence and cached access.
- `src/python_base/common/codes.py`: six-digit response code enum.
- `src/python_base/common/exceptions.py`: typed project exceptions.
- `src/python_base/common/ids.py`: UUID4 generation and validation.
- `src/python_base/common/logging.py`: structlog/stdlib/Uvicorn logging configuration.
- `src/python_base/common/resources.py`: lazy Redis and async database managers.
- `src/python_base/api/response.py`: generic response envelope.
- `src/python_base/api/handlers.py`: framework/project exception mapping.
- `src/python_base/api/middleware.py`: request-ID context middleware.
- `src/python_base/service/health.py`, `src/python_base/api/health.py`, `src/python_base/router/health.py`: health chain.
- `src/python_base/router/v1/root.py`, `src/python_base/router/root.py`: versioned route mounting.
- `src/python_base/main.py`: FastAPI factory and lifespan.
- `src/python_base/cli.py`: Uvicorn launcher.
- `tests/asgi.py`: dependency-free ASGI test client.

---

### Task 1: Typed Configuration and Source Precedence

**Files:**
- Create: `src/python_base/config/__init__.py`
- Create: `src/python_base/config/models.py`
- Create: `src/python_base/config/loader.py`
- Create: `tests/config/test_loader.py`

**Interfaces:**
- Produces: `SettingsLoader.load(cli_args: Sequence[str] | None = None) -> AppSettings`
- Produces: `get_settings() -> AppSettings`
- Produces: `AppSettings.api.route_prefix`, `AppSettings.server`, `logging`, `redis`, `database`, `agent`, `alert`, `channel`, and `record`.

- [ ] **Step 1: Write failing model and precedence tests**

```python
class SettingsLoaderTest(unittest.TestCase):
    def test_route_prefix_is_normalized(self):
        settings = AppSettings(api={"route_prefix": "/internal/"})
        self.assertEqual(settings.api.route_prefix, "/internal")

    def test_cli_overrides_environment_and_yaml(self):
        with TemporaryDirectory() as directory:
            path = Path(directory, "config.yaml")
            path.write_text("server:\n  port: 7000\n", encoding="utf-8")
            with patch.dict(os.environ, {"PYTHON_BASE_SERVER__PORT": "7001"}, clear=False):
                settings = SettingsLoader().load(
                    ["--config-file", str(path), "--server.port", "7002"]
                )
        self.assertEqual(settings.server.port, 7002)
```

- [ ] **Step 2: Run the tests and verify the expected import failure**

Run: `poetry run python -m unittest tests.config.test_loader -v`

Expected: FAIL because `python_base.config.models` and `SettingsLoader` do not exist.

- [ ] **Step 3: Implement immutable nested settings**

```python
class ApiSettings(BaseModel):
    model_config = ConfigDict(frozen=True)
    route_prefix: str = "/api"

    @field_validator("route_prefix")
    @classmethod
    def normalize_route_prefix(cls, value: str) -> str:
        """校验并规范化业务 API 的统一路由前缀。"""
        normalized = "/" + value.strip("/")
        if normalized == "/" or any(part.lower().startswith("v") and part[1:].isdigit() for part in normalized.split("/") if part):
            raise ValueError("route_prefix must be non-root and must not contain an API version")
        return normalized

class AppSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="PYTHON_BASE_",
        env_nested_delimiter="__",
        nested_model_default_partial_update=True,
        extra="forbid",
    )
    app: AppInfoSettings = AppInfoSettings()
    api: ApiSettings = ApiSettings()
    server: ServerSettings = ServerSettings()
    logging: LoggingSettings = LoggingSettings()
    redis: RedisSettings = RedisSettings()
    database: DatabaseSettings = DatabaseSettings()
    agent: AgentSettings = AgentSettings()
    alert: AlertSettings = AlertSettings()
    channel: ChannelSettings = ChannelSettings()
    record: RecordSettings = RecordSettings()
```

Define the nested classes with safe defaults: host `127.0.0.1`, port `8000`, development logging, disabled Redis/MySQL, SQLite URL `sqlite+aiosqlite:///./python_base.db`, empty model reference, and positive timeout/concurrency fields. Use `SecretStr | None` for credentials and URLs that may contain credentials.

- [ ] **Step 4: Implement explicit YAML < environment < CLI merging**

```python
def _deep_merge(base: dict[str, Any], override: Mapping[str, Any]) -> dict[str, Any]:
    """递归合并嵌套配置，确保高优先级来源只覆盖指定字段。"""
    merged = dict(base)
    for key, value in override.items():
        if isinstance(value, Mapping) and isinstance(merged.get(key), Mapping):
            merged[key] = _deep_merge(dict(merged[key]), value)
        else:
            merged[key] = value
    return merged

class SettingsLoader:
    """按 CLI、环境变量、YAML、默认值的顺序构建应用配置。"""

    def load(self, cli_args: Sequence[str] | None = None) -> AppSettings:
        args = list(cli_args or ())
        bootstrap = ArgumentParser(add_help=False)
        bootstrap.add_argument("--config-file", default=os.getenv("PYTHON_BASE_CONFIG_FILE", "config.yaml"))
        namespace, remaining = bootstrap.parse_known_args(args)
        yaml_path = Path(namespace.config_file)
        yaml_values = YamlConfigSettingsSource(AppSettings, yaml_file=yaml_path)() if yaml_path.is_file() else {}
        env_values = EnvSettingsSource(AppSettings)()
        cli_values = CliSettingsSource(AppSettings, cli_parse_args=remaining, cli_kebab_case=True)()
        values = _deep_merge(yaml_values, env_values)
        return AppSettings.model_validate(_deep_merge(values, cli_values))
```

Expose `get_settings()` through `functools.cache`, and add a private cache-clear helper used only by tests.

- [ ] **Step 5: Run configuration tests**

Run: `poetry run python -m unittest tests.config.test_loader -v`

Expected: PASS, including invalid root/version prefixes and secret redaction assertions.

- [ ] **Step 6: Commit**

```bash
git add src/python_base/config tests/config
git commit -m "feat(config): 增加多来源配置加载"
```

### Task 2: Response Codes, Exceptions, and Envelope

**Files:**
- Create: `src/python_base/common/__init__.py`
- Create: `src/python_base/common/codes.py`
- Create: `src/python_base/common/exceptions.py`
- Create: `src/python_base/api/__init__.py`
- Create: `src/python_base/api/response.py`
- Create: `tests/common/test_response.py`

**Interfaces:**
- Produces: `ResponseCode.code: int`, `ResponseCode.message: str`
- Produces: `AppException(response_code, data=None, message=None)`
- Produces: `ApiResponse[T].success(data)` and `.failure(response_code, data=None, message=None)`.

- [ ] **Step 1: Write failing envelope and code tests**

```python
class ResponseContractTest(unittest.TestCase):
    def test_success_envelope(self):
        response = ApiResponse[dict[str, str]].success({"service": "python-base"})
        self.assertEqual(response.model_dump(), {
            "code": 100000,
            "data": {"service": "python-base"},
            "message": "success",
        })

    def test_every_code_is_six_digits(self):
        self.assertTrue(all(100000 <= item.code <= 999999 for item in ResponseCode))
```

- [ ] **Step 2: Verify the tests fail**

Run: `poetry run python -m unittest tests.common.test_response -v`

Expected: FAIL because the common contracts are missing.

- [ ] **Step 3: Implement codes and response envelope**

```python
class ResponseCode(Enum):
    SUCCESS = (100000, "success")
    INVALID_REQUEST = (100001, "invalid request")
    ROUTE_NOT_FOUND = (100002, "route not found")
    METHOD_NOT_ALLOWED = (100003, "method not allowed")
    INTERNAL_ERROR = (100999, "internal server error")
    RESOURCE_NOT_CONFIGURED = (102001, "resource not configured")
    AGENT_NOT_FOUND = (110001, "agent not found")
    MCP_NOT_FOUND = (111001, "mcp not found")
    SKILL_NOT_FOUND = (112001, "skill not found")
    TOOL_NOT_FOUND = (113001, "tool not found")
    ALERT_QUEUE_NOT_CONFIGURED = (114001, "alert queue not configured")
    CHANNEL_NOT_FOUND = (115001, "channel not found")
    WEBHOOK_SOURCE_NOT_FOUND = (116001, "webhook source not found")
    RECORD_SUBMIT_FAILED = (117001, "record submit failed")

    def __init__(self, code: int, message: str) -> None:
        self.code = code
        self.message = message

class ApiResponse(BaseModel, Generic[T]):
    code: int
    data: T | None = None
    message: str

    @classmethod
    def success(cls, data: T | None = None) -> "ApiResponse[T]":
        return cls(code=ResponseCode.SUCCESS.code, data=data, message=ResponseCode.SUCCESS.message)
```

Implement `failure` and `AppException` without exposing exception internals.

- [ ] **Step 4: Run tests and commit**

Run: `poetry run python -m unittest tests.common.test_response -v`

Expected: PASS.

```bash
git add src/python_base/common src/python_base/api tests/common
git commit -m "feat(api): 增加统一响应与业务码"
```

### Task 3: Structured Logging and Request IDs

**Files:**
- Create: `src/python_base/common/ids.py`
- Create: `src/python_base/common/logging.py`
- Create: `src/python_base/api/middleware.py`
- Create: `tests/common/test_logging.py`
- Create: `tests/api/test_request_context.py`

**Interfaces:**
- Produces: `IdGenerator.new() -> str`, `IdGenerator.normalize(value: str | None) -> str`
- Produces: `LoggingManager.configure(settings) -> None`, module-level `log`.
- Produces: `RequestContextMiddleware` that returns `X-Request-ID`.

- [ ] **Step 1: Write failing UUID and context tests**

```python
class IdGeneratorTest(unittest.TestCase):
    def test_invalid_request_id_is_replaced(self):
        generated = IdGenerator().normalize("not-a-uuid")
        UUID(generated)
        self.assertNotEqual(generated, "not-a-uuid")

class RequestContextTest(unittest.IsolatedAsyncioTestCase):
    async def test_response_echoes_valid_request_id(self):
        request_id = str(uuid4())
        response = await asgi_request(app, "GET", "/health", headers={"x-request-id": request_id})
        self.assertEqual(response.headers["x-request-id"], request_id)
```

- [ ] **Step 2: Verify failure**

Run: `poetry run python -m unittest tests.common.test_logging tests.api.test_request_context -v`

Expected: FAIL because ID, logging, middleware, and ASGI helper do not exist.

- [ ] **Step 3: Implement IDs, logging, and middleware**

Configure structlog with contextvars, timestamp, level, exception rendering, and environment-selected `ConsoleRenderer` or `JSONRenderer`. Route stdlib and Uvicorn handlers through the same formatter. Expose `log = structlog.get_logger("python_base")`.

```python
class IdGenerator:
    """生成并校验用于请求和任务关联的 UUID4。"""

    def new(self) -> str:
        """生成新的 UUID4 字符串。"""
        return str(uuid4())

    def normalize(self, value: str | None) -> str:
        if value is not None:
            try:
                return str(UUID(value))
            except ValueError:
                pass
        return self.new()

class RequestContextMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next: RequestResponseEndpoint) -> Response:
        request_id = self._ids.normalize(request.headers.get("x-request-id"))
        clear_contextvars()
        bind_contextvars(request_id=request_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            clear_contextvars()
```

- [ ] **Step 4: Add the dependency-free ASGI helper**

Implement `tests/asgi.py` with `asgi_request(app, method, path, json_body=None, headers=None) -> AsgiResponse`: construct an ASGI HTTP scope, provide one `http.request`, collect `http.response.start/body`, and decode JSON with the standard library.

- [ ] **Step 5: Run tests and commit**

Run: `poetry run python -m unittest tests.common.test_logging tests.api.test_request_context -v`

Expected: PASS and no context remains bound after each request.

```bash
git add src/python_base/common src/python_base/api tests/asgi.py tests/common tests/api
git commit -m "feat(logging): 增加结构化日志与请求链路"
```

### Task 4: Lazy Common Resources

**Files:**
- Create: `src/python_base/common/resources.py`
- Create: `tests/common/test_resources.py`

**Interfaces:**
- Produces: `RedisManager.get() -> redis.asyncio.Redis`, `close() -> None`
- Produces: `AsyncDatabase.get_engine() -> AsyncEngine`, `close() -> None`
- Produces: `ApplicationResources.close() -> None`, module-level `resources`.

- [ ] **Step 1: Write failing lazy/singleton/close tests**

Use `unittest.mock.patch` to assert constructors are not called in `__init__`, concurrent first access returns the same object, disabled resources raise `AppException(RESOURCE_NOT_CONFIGURED)`, and repeated `close()` invokes the underlying close/dispose once.

- [ ] **Step 2: Verify failure**

Run: `poetry run python -m unittest tests.common.test_resources -v`

Expected: FAIL because resource managers are missing.

- [ ] **Step 3: Implement resource managers**

```python
class AsyncDatabase:
    """延迟创建并管理单个 SQLAlchemy 异步引擎。"""

    def __init__(self, url: SecretStr | None, enabled: bool) -> None:
        self._url = url
        self._enabled = enabled
        self._engine: AsyncEngine | None = None
        self._lock = asyncio.Lock()

    async def get_engine(self) -> AsyncEngine:
        if not self._enabled or self._url is None:
            raise AppException(ResponseCode.RESOURCE_NOT_CONFIGURED)
        async with self._lock:
            if self._engine is None:
                self._engine = create_async_engine(self._url.get_secret_value())
            return self._engine
```

Implement equivalent Redis behavior and idempotent close. `ApplicationResources` owns one Redis manager plus named MySQL and SQLite `AsyncDatabase` instances. Expose `resources = ApplicationResources()` without configured connectors; `create_app` calls `resources.configure(settings)`. `configure` rejects settings changes while a connector is initialized, while `close` clears connectors so test app factories can configure the singleton again. Importing the module must not connect or create an engine.

- [ ] **Step 4: Run tests and commit**

Run: `poetry run python -m unittest tests.common.test_resources -v`

Expected: PASS without network or database access.

```bash
git add src/python_base/common/resources.py tests/common/test_resources.py
git commit -m "feat(common): 增加延迟初始化资源管理"
```

### Task 5: Unified Error Handling and Health Chain

**Files:**
- Create: `src/python_base/api/handlers.py`
- Create: `src/python_base/service/__init__.py`
- Create: `src/python_base/service/health.py`
- Create: `src/python_base/api/health.py`
- Create: `src/python_base/router/__init__.py`
- Create: `src/python_base/router/health.py`
- Create: `src/python_base/router/v1/__init__.py`
- Create: `src/python_base/router/v1/root.py`
- Create: `src/python_base/router/root.py`
- Create: `src/python_base/main.py`
- Create: `tests/api/test_application.py`

**Interfaces:**
- Produces: `create_app(settings: AppSettings | None = None) -> FastAPI`
- Produces: `GET /health` with `ApiResponse[HealthResponse]`.
- Produces: empty V1 router mounted at `{route_prefix}/v1`.

- [ ] **Step 1: Write failing ASGI behavior tests**

```python
class ApplicationTest(unittest.IsolatedAsyncioTestCase):
    async def test_health_uses_unified_response(self):
        response = await asgi_request(create_app(test_settings), "GET", "/health")
        self.assertEqual(response.status, 200)
        self.assertEqual(response.json["code"], 100000)

    async def test_unknown_route_is_business_error(self):
        response = await asgi_request(create_app(test_settings), "GET", "/missing")
        self.assertEqual(response.status, 200)
        self.assertEqual(response.json["code"], 100002)
```

Also test method-not-allowed `100003`, validation `100001` using a test-only route, internal error `100999` with `request_id`, custom route prefix mounting, and absence of `/api/v2`.

- [ ] **Step 2: Verify failure**

Run: `poetry run python -m unittest tests.api.test_application -v`

Expected: FAIL because the app factory and route chain do not exist.

- [ ] **Step 3: Implement health Service/API/Router**

```python
@dataclass(frozen=True, slots=True)
class HealthStatus:
    service: str
    version: str
    healthy: bool

class HealthResponse(BaseModel):
    service: str
    version: str
    healthy: bool

class HealthService:
    """返回不触发外部连接的进程存活信息。"""

    def check(self) -> HealthStatus:
        return HealthStatus(service=self._name, version=self._version, healthy=True)

class HealthAPI:
    def get(self) -> ApiResponse[HealthResponse]:
        status = self._service.check()
        return ApiResponse[HealthResponse].success(HealthResponse.model_validate(status, from_attributes=True))
```

Register the endpoint with `router.add_api_route("/health", health_api.get, methods=["GET"])`; API code must not own an `APIRouter`.

- [ ] **Step 4: Implement exception handlers and app factory**

Map project exceptions, `RequestValidationError`, `StarletteHTTPException` 404/405, and unknown exceptions to `JSONResponse(status_code=200, content=ApiResponse.failure(response_code, data=data, message=message).model_dump())`. Log unknown exceptions with `log.exception` and include only `request_id` in response data.

`create_app` configures logging, creates resources/services/APIs, installs `RequestContextMiddleware`, registers handlers, mounts `/health`, and includes V1 under `settings.api.route_prefix + "/v1"`. Its lifespan closes `ApplicationResources`.

- [ ] **Step 5: Run tests and commit**

Run: `poetry run python -m unittest tests.api.test_application -v`

Expected: PASS; every generated JSON response has exactly `code`, `data`, `message`.

```bash
git add src/python_base/api src/python_base/service src/python_base/router src/python_base/main.py tests/api
git commit -m "feat(web): 增加健康接口与 ASGI 应用"
```

### Task 6: Project CLI and Foundation Verification

**Files:**
- Create: `src/python_base/cli.py`
- Modify: `pyproject.toml`
- Modify: `README.md`
- Create: `tests/test_cli.py`

**Interfaces:**
- Produces: `python_base.cli.main(cli_args: Sequence[str] | None = None) -> None`
- Produces: Poetry script `python-base = "python_base.cli:main"`.

- [ ] **Step 1: Write a failing Uvicorn delegation test**

```python
class CliTest(unittest.TestCase):
    @patch("python_base.cli.uvicorn.run")
    def test_cli_passes_server_settings(self, mock_run):
        main(["--server.host", "0.0.0.0", "--server.port", "9000"])
        mock_run.assert_called_once()
        self.assertEqual(mock_run.call_args.kwargs["host"], "0.0.0.0")
        self.assertEqual(mock_run.call_args.kwargs["port"], 9000)
        self.assertIsNone(mock_run.call_args.kwargs["log_config"])
```

- [ ] **Step 2: Verify failure**

Run: `poetry run python -m unittest tests.test_cli -v`

Expected: FAIL because the CLI does not exist.

- [ ] **Step 3: Implement the CLI and project script**

```python
def main(cli_args: Sequence[str] | None = None) -> None:
    """加载项目配置并使用 Uvicorn 运行 FastAPI ASGI 应用。"""
    args = list(sys.argv[1:] if cli_args is None else cli_args)
    settings = SettingsLoader().load(args)
    LoggingManager.configure(settings)
    uvicorn.run(
        create_app(settings),
        host=settings.server.host,
        port=settings.server.port,
        log_level=settings.logging.level.lower(),
        log_config=None,
    )
```

Add `[project.scripts]` to `pyproject.toml`. Document `poetry run python-base`, YAML/env/CLI examples, `/health`, and the default `/api/v1` prefix in README.

- [ ] **Step 4: Run complete foundation verification**

Run:

```bash
poetry check
poetry run python -m compileall src
poetry run python -m unittest discover -s tests
```

Expected: all commands exit `0`. If `poetry` is unavailable, install/activate the user-managed Poetry executable before continuing; do not modify project dependencies.

- [ ] **Step 5: Commit**

```bash
git add pyproject.toml README.md src/python_base/cli.py tests/test_cli.py
git commit -m "feat(cli): 增加 Uvicorn 服务入口"
```
