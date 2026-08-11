import logging
from dataclasses import dataclass
from typing import Any

import structlog


LOGGER_NAMES = ("", "uvicorn", "uvicorn.error", "uvicorn.access")


@dataclass
class LoggerState:
    handlers: list[logging.Handler]
    filters: list[logging.Filter]
    level: int
    disabled: bool
    propagate: bool


def capture_logging_state() -> tuple[dict[str, LoggerState], dict[str, Any]]:
    """保存会被应用日志配置修改的全部进程级状态。"""
    logger_states = {}
    for name in LOGGER_NAMES:
        logger = logging.getLogger(name)
        logger_states[name] = LoggerState(
            handlers=list(logger.handlers),
            filters=list(logger.filters),
            level=logger.level,
            disabled=logger.disabled,
            propagate=logger.propagate,
        )
    return logger_states, dict(structlog.get_config())


def restore_logging_state(
    state: tuple[dict[str, LoggerState], dict[str, Any]],
) -> None:
    """精确恢复 logger 属性和 structlog 全局配置，避免测试顺序污染。"""
    logger_states, structlog_config = state
    for name, original in logger_states.items():
        logger = logging.getLogger(name)
        logger.handlers[:] = original.handlers
        logger.filters[:] = original.filters
        logger.setLevel(original.level)
        logger.disabled = original.disabled
        logger.propagate = original.propagate
    structlog.reset_defaults()
    structlog.configure(**structlog_config)


# 相关测试必须在导入应用入口前导入本模块，才能保存测试发现前的状态。
DISCOVERY_LOGGING_STATE = capture_logging_state()
