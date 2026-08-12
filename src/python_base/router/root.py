from fastapi import APIRouter

from python_base.api.health import HealthAPI
from python_base.api.v1.alerts import AlertAPI
from python_base.router.health import create_health_router
from python_base.router.v1.root import create_v1_router


def create_root_router(
    health_api: HealthAPI,
    alert_api: AlertAPI,
    route_prefix: str,
) -> APIRouter:
    """组装无版本健康路由和带固定 V1 版本的业务路由。"""
    router = APIRouter()
    router.include_router(create_health_router(health_api))
    router.include_router(create_v1_router(alert_api), prefix=f"{route_prefix}/v1")
    return router
