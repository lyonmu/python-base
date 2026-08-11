from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from structlog.contextvars import bind_contextvars, clear_contextvars

from python_base.common.ids import IdGenerator


class RequestContextMiddleware(BaseHTTPMiddleware):
    """为每个 HTTP 请求绑定并返回独立的请求 ID。"""

    def __init__(self, app) -> None:
        super().__init__(app)
        self._ids = IdGenerator()

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        """规范化请求 ID，并将其绑定到当前请求的日志上下文。"""
        request_id = self._ids.normalize(request.headers.get("x-request-id"))
        request.state.request_id = request_id
        # 先清除当前执行上下文，防止复用任务时继承上一请求的关联字段。
        clear_contextvars()
        bind_contextvars(request_id=request_id)
        try:
            response = await call_next(request)
            response.headers["X-Request-ID"] = request_id
            return response
        finally:
            # 无论响应成功或异常，都不得让请求上下文泄漏到后续任务。
            clear_contextvars()
