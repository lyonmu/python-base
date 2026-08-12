from typing import Any
from traceback import walk_tb

from fastapi import Request
from fastapi.encoders import jsonable_encoder
from fastapi.exceptions import RequestValidationError
from starlette.exceptions import HTTPException as StarletteHTTPException
from starlette.responses import JSONResponse

from python_base.api.response import ApiResponse
from python_base.common.codes import ResponseCode
from python_base.common.exceptions import AppException
from python_base.common.logging import log


def _failure_response(
    response_code: ResponseCode,
    data: Any = None,
    message: str | None = None,
    headers: dict[str, str] | None = None,
) -> JSONResponse:
    return JSONResponse(
        status_code=200,
        content=jsonable_encoder(
            ApiResponse[Any].failure(
                response_code,
                data=data,
                message=message,
            ).model_dump()
        ),
        headers=headers,
    )


async def app_exception_handler(
    request: Request,
    error: AppException,
) -> JSONResponse:
    return _failure_response(
        error.response_code,
        data=error.data,
        message=error.message,
    )


async def validation_exception_handler(
    request: Request,
    error: RequestValidationError,
) -> JSONResponse:
    safe_errors = [
        {
            key: item[key]
            for key in ("type", "loc", "msg")
            if key in item
        }
        for item in error.errors()
    ]
    return _failure_response(
        ResponseCode.INVALID_REQUEST,
        data=safe_errors,
    )


async def http_exception_handler(
    request: Request,
    error: StarletteHTTPException,
) -> JSONResponse:
    response_code = {
        404: ResponseCode.ROUTE_NOT_FOUND,
        405: ResponseCode.METHOD_NOT_ALLOWED,
    }.get(error.status_code, ResponseCode.INVALID_REQUEST)
    return _failure_response(response_code)


async def unknown_exception_handler(
    request: Request,
    error: Exception,
) -> JSONResponse:
    request_id = request.state.request_id
    stack_frames = []
    current: BaseException | None = error
    seen: set[int] = set()
    while current is not None and id(current) not in seen:
        seen.add(id(current))
        stack_frames.extend(
            {
                "filename": frame.f_code.co_filename,
                "function": frame.f_code.co_name,
                "lineno": lineno,
            }
            for frame, lineno in walk_tb(current.__traceback__)
        )
        current = (
            current.__cause__
            if current.__cause__ is not None
            else current.__context__
        )
    # 中间件与异常处理器可能处于不同 task，显式传递响应所用 ID 最可靠。
    log.error(
        "unhandled_application_exception",
        path=request.url.path,
        request_id=request_id,
        exception_type=type(error).__name__,
        stack_frames=stack_frames,
    )
    return _failure_response(
        ResponseCode.INTERNAL_ERROR,
        data={"request_id": request_id},
        headers={"X-Request-ID": request_id},
    )
