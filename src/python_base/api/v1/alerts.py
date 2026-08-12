from typing import Any

from fastapi import Request
from pydantic import BaseModel, ConfigDict

from python_base.api.response import ApiResponse
from python_base.service.alert import AlertService
from python_base.webhooks.models import WebhookEnvelope


class AlertRequest(BaseModel):
    """定义 V1 Alert 接口接受的供应商载荷信封。"""

    model_config = ConfigDict(frozen=True)

    source: str
    payload: dict[str, Any]

    def to_envelope(self, request: Request) -> WebhookEnvelope:
        return WebhookEnvelope(
            source=self.source,
            payload=self.payload,
            headers=dict(request.headers),
            request_id=request.state.request_id,
        )


class AlertReceipt(BaseModel):
    """仅返回已成功入队 Alert 的稳定标识。"""

    model_config = ConfigDict(frozen=True)

    alert_id: str


class AlertAPI:
    def __init__(self, service: AlertService) -> None:
        self._service = service

    async def create(
        self,
        alert_request: AlertRequest,
        request: Request,
    ) -> ApiResponse[AlertReceipt]:
        alert = await self._service.receive(alert_request.to_envelope(request))
        return ApiResponse[AlertReceipt].success(
            AlertReceipt(alert_id=alert.alert_id)
        )
