from python_base.agents.models import AgentSpec
from python_base.common.codes import ResponseCode
from python_base.common.exceptions import AppException


class AgentRegistry:
    """按唯一名称预注册并查找 Agent 定义。"""

    def __init__(self) -> None:
        self._items: dict[str, AgentSpec] = {}

    def register(self, spec: AgentSpec) -> None:
        if spec.name in self._items:
            raise AppException(ResponseCode.AGENT_ALREADY_REGISTERED)
        self._items[spec.name] = spec

    def get(self, name: str) -> AgentSpec:
        try:
            return self._items[name]
        except KeyError as error:
            raise AppException(
                ResponseCode.AGENT_NOT_FOUND,
                data={"name": name},
            ) from error

    def resolve(self, names: tuple[str, ...]) -> list[AgentSpec]:
        return [self.get(name) for name in names]
