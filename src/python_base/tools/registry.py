from python_base.common.codes import ResponseCode
from python_base.common.exceptions import AppException
from python_base.tools.models import ToolSpec


class ToolRegistry:
    """按唯一名称注册并解析本地工具。"""

    def __init__(self) -> None:
        self._items: dict[str, ToolSpec] = {}

    def register(self, spec: ToolSpec) -> None:
        if spec.name in self._items:
            raise AppException(ResponseCode.TOOL_ALREADY_REGISTERED)
        self._items[spec.name] = spec

    def get(self, name: str) -> ToolSpec:
        try:
            return self._items[name]
        except KeyError as error:
            raise AppException(
                ResponseCode.TOOL_NOT_FOUND,
                data={"name": name},
            ) from error

    def resolve(self, names: tuple[str, ...]) -> list[ToolSpec]:
        return [self.get(name) for name in names]
