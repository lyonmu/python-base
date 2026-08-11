# 基础计划最终审查统一修复报告

## 范围与提交

- 实现提交：`c557331 fix(foundation): 完成基础计划最终审查修复`
- 报告提交：本文件紧随实现提交单独提交。
- 范围仅包含 foundation web/config 最终审查项；未增加依赖，未实现 Agent 或 Alert 后续功能。

## 发现映射

1. `python_base.main.app`：增加 `app = create_app()`；import/reload 测试确认得到 `FastAPI`，且 `uvicorn.run`、`Redis.from_url`、`create_async_engine` 均未调用。
2. 日志公共字段：`LoggingManager.configure` 同时接收 `LoggingSettings` 与 `AppInfoSettings`，共享 processor 对 structlog、stdlib、Uvicorn 注入 `service` 和 `environment`。
3. 未知异常 request ID：稳定事件名改为 `unhandled_application_exception`，显式记录响应所用 `request_id`；测试确认日志、响应 `data.request_id`、`X-Request-ID` 三者一致。
4. 独立数据库配置：新增嵌套 `database.mysql`、`database.sqlite`，各自包含 `enabled`、`url`、`pool_size`、`max_overflow`；YAML/env/CLI 可独立合并。`ApplicationResources` 同时持有命名 manager，并发首次访问分别延迟初始化。
5. 日志脱敏：renderer 前递归复制并脱敏 password/token/secret/api_key/authorization、组合敏感键及含凭证 URL；结构字段、event 和 exception 文本均覆盖，调用方原始 payload 保持不变。
6. 测试状态隔离：新增 logger/structlog 状态快照工具，精确恢复 root/Uvicorn 的 handlers、filters、level、disabled、propagate 以及 structlog 全局配置。
7. 可靠关闭：Redis/DB 仅在关闭成功后清空句柄；容器以 `gather(return_exceptions=True)` 尝试全部资源，失败句柄保留并可重试，已成功资源不重复关闭。
8. 中文说明：为 `create_app`、lifespan、根 Router 与健康 Router 组装补充简洁中文 docstring/原因注释。
9. 配置文件环境变量：增加 `PYTHON_BASE_CONFIG_FILE` 隔离测试，确认只选择环境变量指定 YAML 路径。该行为现有实现已满足，无生产代码变更。

## TDD 记录

所有命令均通过 `conda run -n python-base poetry ...` 执行。

### RED

- `poetry run python -m unittest tests.test_main -v`：1 项 ERROR，`python_base.main` 缺少 `app`。
- `poetry run python -m unittest tests.common.test_logging -v`：5 项 ERROR，`LoggingManager.configure` 尚不接收 `AppInfoSettings`，公共字段和脱敏测试无法通过。
- `poetry run python -m unittest tests.api.test_application.ApplicationTest.test_unknown_exception_returns_only_request_id -v`：1 项 FAIL，事件名实际为 `unhandled application exception`，不是稳定事件名。
- `poetry run python -m unittest tests.config.test_loader -v`：3 项 ERROR，`database.mysql/sqlite` 被判定为额外字段，嵌套 CLI 参数不可识别。
- `poetry run python -m unittest tests.common.test_resources -v`：2 FAIL、2 ERROR；失败关闭后句柄被提前清空，独立 MySQL/SQLite 配置无法构造。
- `poetry run python -m unittest tests.common.test_logging.LoggingManagerTest.test_sensitive_values_are_recursively_redacted_without_mutating_input -v`：1 项 FAIL，`access_token` 与 `client_secret` 泄露，推动组合敏感键修复。
- `PYTHON_BASE_CONFIG_FILE` 用例首次即通过，是对已有正确行为的隔离回归测试；logger 状态恢复与中文 docstring 属于测试卫生/文档，不改变生产行为，未制造人工 RED。

### GREEN

- `poetry run python -m unittest tests.test_main -v`：1/1 OK。
- `poetry run python -m unittest tests.common.test_logging -v`：9/9 OK。
- `poetry run python -m unittest tests.api.test_application.ApplicationTest.test_unknown_exception_returns_only_request_id -v`：1/1 OK。
- `poetry run python -m unittest tests.config.test_loader -v`：11/11 OK。
- `poetry run python -m unittest tests.common.test_resources -v`：12/12 OK。
- 组合敏感键目标用例：1/1 OK。

## 最终验证

- `conda run -n python-base poetry run python -m unittest discover -s tests`：`Ran 54 tests`，`OK`。
- `conda run -n python-base poetry check`：`All set!`。
- `conda run -n python-base poetry run python -m compileall src`：退出码 0。
- `conda run -n python-base poetry run git diff --check`：退出码 0，无输出。

## 自查与遗留

- 自查覆盖应用 import 边界、共享日志 processor、脱敏不修改原对象、异常链路 ID、配置来源合并、资源并发/关闭重试及统一 HTTP envelope；未发现 Critical 或 Important 遗留。
- HTTP JSON 仍固定返回 200 和统一 `{code, data, message}` envelope。
- 测试运行时可见默认 development DEBUG 日志，这是模块级 ASGI app 按默认配置初始化日志的预期输出，不涉及网络监听或资源连接。
