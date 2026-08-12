from fastapi import APIRouter

from python_base.api.v1.alerts import AlertAPI
from python_base.router.v1.alerts import create_alert_router


router = APIRouter()


def create_v1_router(alert_api: AlertAPI) -> APIRouter:
    """组装 V1 业务路由，同时保留模块级扩展路由。"""
    v1_router = APIRouter()
    v1_router.include_router(router)
    v1_router.include_router(create_alert_router(alert_api))
    return v1_router
