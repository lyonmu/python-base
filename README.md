# python-base

Python Agent 服务基础骨架，提供分层配置、统一日志、统一响应和 FastAPI Web 入口。

## 配置

配置按“默认值 < YAML < 环境变量 < CLI 参数”的优先级合并，高优先级仅覆盖明确指定的字段。默认读取当前目录的 `config.yaml`；可通过环境变量 `PYTHON_BASE_CONFIG_FILE` 或 CLI 参数 `--config-file` 指定其他文件。

YAML 示例：

```yaml
server:
  host: 0.0.0.0
  port: 8000
logging:
  level: INFO
```

环境变量使用 `PYTHON_BASE_` 前缀和双下划线表示嵌套字段：

```bash
PYTHON_BASE_SERVER__PORT=9000 conda run -n python-base poetry run python-base
```

CLI 参数使用点号访问嵌套字段：

```bash
conda run -n python-base poetry run python-base --server.host 0.0.0.0 --server.port 9000 --logging.level INFO
```

## 接口

- 健康检查：`GET /health`
- Alert 接收：`POST {route_prefix}/v1/alerts`，`route_prefix` 默认为 `/api`
- 所有响应统一为 `{"code": 100000, "data": ..., "message": "success"}` 结构；HTTP 状态码保持 `200`，业务结果由 `code` 表示。

Alert 请求由来源标识和供应商原始载荷组成：

```json
{
  "source": "monitor",
  "payload": {
    "title": "CPU",
    "severity": "critical"
  }
}
```

只有 `AlertQueue.enqueue` 成功后接口才返回成功。成功响应为 HTTP `200`、业务码 `100000`，`data` 仅包含 `alert_id`，不包含 `status` 或 `accepted`：

```json
{
  "code": 100000,
  "data": {"alert_id": "生成的告警标识"},
  "message": "success"
}
```

部署方必须通过 `create_app(..., alert_dependencies=AlertDependencies(...))` 注入 `WebhookAdapterRegistry`、`AlertNormalizer` 和 `AlertQueue` 协议实现。默认依赖仅保证应用和 `/health` 可以启动，不注册供应商 adapter，也不配置 Queue；Alert 请求在 Queue 缺失时返回业务码 `114001`，enqueue 失败时返回 `114002`，来源未注册时返回 `116001`，请求校验失败返回 `100001`，且不会在未接收 Alert 时返回成功。

该接口的协议边界止于 adapter 解码、Alert 规范化和入队确认。项目提供默认 `PassThroughConverger`，但不提供具体收敛规则或收敛状态持久化实现；同时不提供具体 Queue、供应商 adapter、Channel 投递或 Record 存储实现，也不会在模块导入时执行外部 I/O。成功入队不表示后续分析或投递成功。

`payload` 会作为 Alert 的原始载荷进入后续处理，并可能形成 raw Record。部署方负责在 adapter、日志、Queue 和 Record 实现中执行敏感字段过滤、访问控制、加密、保留期限及合规审计；基础骨架不会自动判定或清洗供应商秘密与个人数据。

启动后可检查健康状态：

```bash
curl http://127.0.0.1:8000/health
```
