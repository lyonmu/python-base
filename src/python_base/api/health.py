from pydantic import BaseModel

from python_base.api.response import ApiResponse
from python_base.service.health import HealthService


class HealthResponse(BaseModel):
    service: str
    version: str
    healthy: bool


class HealthAPI:
    def __init__(self, service: HealthService) -> None:
        self._service = service

    def get(self) -> ApiResponse[HealthResponse]:
        status = self._service.check()
        data = HealthResponse.model_validate(status, from_attributes=True)
        return ApiResponse[HealthResponse].success(data)
