from pydantic import (
    BaseModel,
    ConfigDict,
    NonNegativeInt,
    PositiveFloat,
    PositiveInt,
    SecretStr,
)
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class FrozenSettingsModel(BaseModel):
    """为所有嵌套配置提供不可变且拒绝额外字段的统一约束。"""

    model_config = ConfigDict(frozen=True, extra="forbid")


class AppInfoSettings(FrozenSettingsModel):
    """定义应用标识与运行环境信息。"""

    name: str = "python-base"
    version: str = "0.1.0"
    environment: str = "development"


class ApiSettings(FrozenSettingsModel):
    """定义业务 API 的统一路由配置。"""

    route_prefix: str = "/api"

    @field_validator("route_prefix")
    @classmethod
    def normalize_route_prefix(cls, value: str) -> str:
        """校验并规范化业务 API 的统一路由前缀。"""
        normalized = "/" + value.strip("/")
        has_version = any(
            part.lower().startswith("v") and part[1:].isdigit()
            for part in normalized.split("/")
            if part
        )
        if normalized == "/" or has_version:
            raise ValueError(
                "route_prefix must be non-root and must not contain an API version"
            )
        return normalized


class ServerSettings(FrozenSettingsModel):
    """定义应用服务器的监听配置。"""

    host: str = "127.0.0.1"
    port: PositiveInt = 8000


class LoggingSettings(FrozenSettingsModel):
    """定义应用日志级别与输出格式。"""

    level: str = "DEBUG"
    json_output: bool = False


class RedisSettings(FrozenSettingsModel):
    """定义 Redis 功能开关与连接信息。"""

    enabled: bool = False
    url: SecretStr | None = None


class MySQLSettings(FrozenSettingsModel):
    """定义 MySQL 开关、连接地址与异步连接池容量。"""

    enabled: bool = False
    url: SecretStr | None = None
    pool_size: PositiveInt | None = 5
    max_overflow: NonNegativeInt | None = 10


class SQLiteSettings(FrozenSettingsModel):
    """定义 SQLite 开关、连接地址与可选连接池容量。"""

    enabled: bool = True
    url: SecretStr | None = SecretStr("sqlite+aiosqlite:///./python_base.db")
    pool_size: PositiveInt | None = None
    max_overflow: NonNegativeInt | None = None


class DatabaseSettings(FrozenSettingsModel):
    """分别保存可同时启用的 MySQL 与 SQLite 配置。"""

    mysql: MySQLSettings = MySQLSettings()
    sqlite: SQLiteSettings = SQLiteSettings()


class AgentSettings(FrozenSettingsModel):
    """定义 Agent 模型与执行限制。"""

    model_reference: str = ""
    timeout_seconds: PositiveFloat = 30.0
    max_concurrency: PositiveInt = 1


class AlertSettings(FrozenSettingsModel):
    """定义告警处理的超时与并发限制。"""

    timeout_seconds: PositiveFloat = 30.0
    max_concurrency: PositiveInt = 1


class ChannelSettings(FrozenSettingsModel):
    """定义渠道处理的超时与并发限制。"""

    timeout_seconds: PositiveFloat = 30.0
    max_concurrency: PositiveInt = 1


class RecordSettings(FrozenSettingsModel):
    """定义记录处理的超时与并发限制。"""

    timeout_seconds: PositiveFloat = 30.0
    max_concurrency: PositiveInt = 1


class AppSettings(BaseSettings):
    """应用的完整、不可变配置快照。"""

    model_config = SettingsConfigDict(
        env_prefix="PYTHON_BASE_",
        env_nested_delimiter="__",
        nested_model_default_partial_update=True,
        extra="forbid",
        frozen=True,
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
