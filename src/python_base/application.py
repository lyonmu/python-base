from contextlib import asynccontextmanager
from dataclasses import dataclass

from fastapi import FastAPI
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException

from python_base.api.handlers import (
    app_exception_handler,
    http_exception_handler,
    unknown_exception_handler,
    validation_exception_handler,
)
from python_base.api.health import HealthAPI
from python_base.api.middleware import RequestContextMiddleware
from python_base.api.v1.alerts import AlertAPI
from python_base.alerts.normalizer import AlertNormalizer
from python_base.alerts.queue import AlertQueue
from python_base.common.exceptions import AppException
from python_base.common.ids import IdGenerator
from python_base.common.logging import LoggingManager
from python_base.common.resources import resources
from python_base.config.loader import get_settings
from python_base.config.models import AppSettings
from python_base.router.root import create_root_router
from python_base.service.alert import AlertService
from python_base.service.health import HealthService
from python_base.webhooks.registry import WebhookAdapterRegistry


@dataclass(frozen=True)
class AlertDependencies:
    """保存由部署环境显式提供的 Alert 接收协议实现。"""

    adapters: WebhookAdapterRegistry
    normalizer: AlertNormalizer
    queue: AlertQueue | None


def create_app(
    settings: AppSettings | None = None,
    alert_dependencies: AlertDependencies | None = None,
) -> FastAPI:
    """按配置组装 FastAPI、公共资源生命周期和 Router 三层依赖。"""
    app_settings = settings or get_settings()
    dependencies = alert_dependencies or AlertDependencies(
        adapters=WebhookAdapterRegistry(),
        normalizer=AlertNormalizer(IdGenerator()),
        queue=None,
    )

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        """启动时配置进程日志和延迟连接器，退出时释放已创建资源。"""
        LoggingManager.configure(app_settings.logging, app_settings.app)
        resources.configure(app_settings)
        try:
            yield
        finally:
            await resources.close()

    app = FastAPI(
        lifespan=lifespan,
        openapi_url=None,
        docs_url=None,
        redoc_url=None,
    )
    app.add_middleware(RequestContextMiddleware)
    app.add_exception_handler(AppException, app_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(Exception, unknown_exception_handler)

    health_service = HealthService(
        name=app_settings.app.name,
        version=app_settings.app.version,
    )
    health_api = HealthAPI(health_service)
    alert_api = AlertAPI(
        AlertService(
            adapters=dependencies.adapters,
            normalizer=dependencies.normalizer,
            queue=dependencies.queue,
        )
    )
    app.include_router(
        create_root_router(
            health_api=health_api,
            alert_api=alert_api,
            route_prefix=app_settings.api.route_prefix,
        )
    )
    return app
