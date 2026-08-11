from pydantic import BaseModel, ConfigDict, PositiveFloat, PositiveInt, SecretStr
from pydantic import field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class FrozenSettingsModel(BaseModel):
    """为所有嵌套配置提供不可变且拒绝额外字段的统一约束。"""

    model_config = ConfigDict(frozen=True, extra="forbid")


class AppInfoSettings(FrozenSettingsModel):
    name: str = "python-base"
    version: str = "0.1.0"
    environment: str = "development"


class ApiSettings(FrozenSettingsModel):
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
    host: str = "127.0.0.1"
    port: PositiveInt = 8000


class LoggingSettings(FrozenSettingsModel):
    level: str = "DEBUG"
    json_output: bool = False


class RedisSettings(FrozenSettingsModel):
    enabled: bool = False
    url: SecretStr | None = None


class DatabaseSettings(FrozenSettingsModel):
    mysql_enabled: bool = False
    url: SecretStr | None = SecretStr("sqlite+aiosqlite:///./python_base.db")


class AgentSettings(FrozenSettingsModel):
    model_reference: str = ""
    timeout_seconds: PositiveFloat = 30.0
    max_concurrency: PositiveInt = 1


class AlertSettings(FrozenSettingsModel):
    timeout_seconds: PositiveFloat = 30.0
    max_concurrency: PositiveInt = 1


class ChannelSettings(FrozenSettingsModel):
    timeout_seconds: PositiveFloat = 30.0
    max_concurrency: PositiveInt = 1


class RecordSettings(FrozenSettingsModel):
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
