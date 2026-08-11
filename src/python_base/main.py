from contextlib import asynccontextmanager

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
from python_base.common.exceptions import AppException
from python_base.common.logging import LoggingManager
from python_base.common.resources import resources
from python_base.config.loader import get_settings
from python_base.config.models import AppSettings
from python_base.router.root import create_root_router
from python_base.service.health import HealthService


def create_app(settings: AppSettings | None = None) -> FastAPI:
    """按配置组装 FastAPI、公共资源生命周期和 Router 三层依赖。"""
    app_settings = settings or get_settings()
    LoggingManager.configure(app_settings.logging, app_settings.app)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        """启动时仅装配延迟连接器，退出时统一释放已创建资源。"""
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
    app.include_router(
        create_root_router(
            health_api=health_api,
            route_prefix=app_settings.api.route_prefix,
        )
    )
    return app


# ASGI Server 导入此对象时只完成组装，不监听端口也不初始化外部连接。
app = create_app()
