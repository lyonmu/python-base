import logging
import re
from collections.abc import Mapping
from typing import Any

import structlog
from structlog.processors import JSONRenderer
from structlog.stdlib import ProcessorFormatter

from python_base.config.models import AppInfoSettings, LoggingSettings


log = structlog.get_logger("python_base")

_REDACTED = "[REDACTED]"
_SENSITIVE_KEYS = {
    "api_key",
    "apikey",
    "authorization",
    "credential",
    "credentials",
    "password",
    "passwd",
    "private_key",
    "secret",
    "token",
}
_CREDENTIAL_URL = re.compile(
    r"(?P<scheme>[a-zA-Z][a-zA-Z0-9+.-]*://)[^/@\s]+@"
)
_INLINE_SECRET = re.compile(
    r"(?i)\b(password|passwd|token|secret|api[_-]?key|authorization)"
    r"(\s*[=:]\s*)(Bearer\s+[^\s,;]+|[^\s,;]+)"
)


def _redact_string(value: str) -> str:
    redacted = _CREDENTIAL_URL.sub(r"\g<scheme>[REDACTED]@", value)
    return _INLINE_SECRET.sub(r"\1\2[REDACTED]", redacted)


def _redact_value(value: Any, key: str | None = None) -> Any:
    normalized_key = key.lower().replace("-", "_") if key else None
    has_sensitive_suffix = normalized_key is not None and any(
        normalized_key.endswith(f"_{sensitive_key}")
        for sensitive_key in _SENSITIVE_KEYS
    )
    if normalized_key in _SENSITIVE_KEYS or has_sensitive_suffix:
        return _REDACTED
    if isinstance(value, Mapping):
        return {
            item_key: _redact_value(item_value, str(item_key))
            for item_key, item_value in value.items()
        }
    if isinstance(value, list):
        return [_redact_value(item) for item in value]
    if isinstance(value, tuple):
        return tuple(_redact_value(item) for item in value)
    if isinstance(value, str):
        return _redact_string(value)
    return value


def _redact_event(
    logger: Any, method_name: str, event_dict: dict[str, Any]
) -> dict[str, Any]:
    """复制并递归脱敏日志事件，不修改调用方持有的原始对象。"""
    return _redact_value(event_dict)


class LoggingManager:
    """统一配置 structlog、标准库日志和 Uvicorn 日志。"""

    @staticmethod
    def configure(
        settings: LoggingSettings,
        app_info: AppInfoSettings,
    ) -> None:
        """按环境格式配置单一日志处理链，并支持安全地重复调用。"""
        level = logging.getLevelNamesMapping().get(settings.level.upper())
        if not isinstance(level, int):
            raise ValueError(f"invalid logging level: {settings.level}")

        def add_app_info(
            logger: Any, method_name: str, event_dict: dict[str, Any]
        ) -> dict[str, Any]:
            """为所有日志来源注入不可缺失的应用身份字段。"""
            event_dict["service"] = app_info.name
            event_dict["environment"] = app_info.environment
            return event_dict

        shared_processors = [
            structlog.contextvars.merge_contextvars,
            add_app_info,
            structlog.stdlib.add_logger_name,
            structlog.stdlib.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
            _redact_event,
        ]
        renderer = (
            JSONRenderer()
            if settings.json_output
            else structlog.dev.ConsoleRenderer()
        )
        formatter = ProcessorFormatter(
            foreign_pre_chain=shared_processors,
            processors=[ProcessorFormatter.remove_processors_meta, renderer],
        )
        handler = logging.StreamHandler()
        handler.setFormatter(formatter)

        # 替换而非追加根处理器，避免重复配置后日志被重复输出。
        root_logger = logging.getLogger()
        root_logger.handlers[:] = [handler]
        root_logger.setLevel(level)

        # Uvicorn 统一向根日志传播，确保访问日志和应用日志使用相同格式。
        for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
            logger = logging.getLogger(name)
            logger.handlers.clear()
            logger.setLevel(level)
            logger.propagate = True

        structlog.configure(
            processors=[
                *shared_processors,
                ProcessorFormatter.wrap_for_formatter,
            ],
            wrapper_class=structlog.make_filtering_bound_logger(level),
            logger_factory=structlog.stdlib.LoggerFactory(),
            cache_logger_on_first_use=True,
        )
