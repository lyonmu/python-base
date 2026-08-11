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
- 业务接口默认前缀：`/api/v1`
- 所有响应统一为 `{"code": 100000, "data": ..., "message": "success"}` 结构；HTTP 状态码保持 `200`，业务结果由 `code` 表示。

启动后可检查健康状态：

```bash
curl http://127.0.0.1:8000/health
```
