from fastapi import APIRouter

from python_base.api.response import ApiResponse
from python_base.api.v1.alerts import AlertAPI, AlertReceipt


def create_alert_router(alert_api: AlertAPI) -> APIRouter:
    """注册 V1 Alert 接收路由。"""
    router = APIRouter()
    router.add_api_route(
        "/alerts",
        alert_api.create,
        methods=["POST"],
        response_model=ApiResponse[AlertReceipt],
    )
    return router
