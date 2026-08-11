from typing import Any

from python_base.common.codes import ResponseCode


class AppException(Exception):
    """携带可安全返回给调用方的业务错误上下文。"""

    def __init__(
        self,
        response_code: ResponseCode,
        data: Any = None,
        message: str | None = None,
    ) -> None:
        """使用业务码默认消息或明确提供的消息初始化异常。"""
        self.response_code = response_code
        self.data = data
        self.message = response_code.message if message is None else message
        super().__init__(self.message)
