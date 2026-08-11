from fastapi import APIRouter

from python_base.api.health import HealthAPI, HealthResponse
from python_base.api.response import ApiResponse


def create_health_router(health_api: HealthAPI) -> APIRouter:
    """将健康 API 注册为不受业务前缀影响的运维路由。"""
    router = APIRouter()
    router.add_api_route(
        "/health",
        health_api.get,
        methods=["GET"],
        response_model=ApiResponse[HealthResponse],
    )
    return router
