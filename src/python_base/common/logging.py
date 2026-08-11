import logging

import structlog
from structlog.processors import JSONRenderer
from structlog.stdlib import ProcessorFormatter

from python_base.config.models import LoggingSettings


log = structlog.get_logger("python_base")


class LoggingManager:
    """统一配置 structlog、标准库日志和 Uvicorn 日志。"""

    @staticmethod
    def configure(settings: LoggingSettings) -> None:
        """按环境格式配置单一日志处理链，并支持安全地重复调用。"""
        level = logging.getLevelNamesMapping().get(settings.level.upper())
        if not isinstance(level, int):
            raise ValueError(f"invalid logging level: {settings.level}")

        shared_processors = [
            structlog.contextvars.merge_contextvars,
            structlog.stdlib.add_logger_name,
            structlog.stdlib.add_log_level,
            structlog.processors.TimeStamper(fmt="iso", utc=True),
            structlog.processors.StackInfoRenderer(),
            structlog.processors.format_exc_info,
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
