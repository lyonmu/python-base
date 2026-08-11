from python_base.common.codes import ResponseCode
from python_base.common.exceptions import AppException
from python_base.mcp.models import MCPServerSpec


class MCPRegistry:
    """按唯一名称注册并解析 MCP 服务。"""

    def __init__(self) -> None:
        self._items: dict[str, MCPServerSpec] = {}

    def register(self, spec: MCPServerSpec) -> None:
        if spec.name in self._items:
            raise AppException(ResponseCode.MCP_ALREADY_REGISTERED)
        self._items[spec.name] = spec

    def get(self, name: str) -> MCPServerSpec:
        try:
            return self._items[name]
        except KeyError as error:
            raise AppException(
                ResponseCode.MCP_NOT_FOUND,
                data={"name": name},
            ) from error

    def resolve(self, names: tuple[str, ...]) -> list[MCPServerSpec]:
        return [self.get(name) for name in names]
