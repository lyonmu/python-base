from typing import Generic, TypeVar

from pydantic import BaseModel

from python_base.common.codes import ResponseCode

T = TypeVar("T")


class ApiResponse(BaseModel, Generic[T]):
    """定义所有 API 响应共享的业务数据信封。"""

    code: int
    data: T | None = None
    message: str

    @classmethod
    def success(cls, data: T | None = None) -> "ApiResponse[T]":
        """创建成功响应。"""
        return cls(
            code=ResponseCode.SUCCESS.code,
            data=data,
            message=ResponseCode.SUCCESS.message,
        )

    @classmethod
    def failure(
        cls,
        response_code: ResponseCode,
        data: T | None = None,
        message: str | None = None,
    ) -> "ApiResponse[T]":
        """按业务码创建失败响应，并允许覆盖对外消息。"""
        return cls(
            code=response_code.code,
            data=data,
            message=response_code.message if message is None else message,
        )
