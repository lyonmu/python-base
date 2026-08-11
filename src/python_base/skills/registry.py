from python_base.common.codes import ResponseCode
from python_base.common.exceptions import AppException
from python_base.skills.models import SkillSpec


class SkillRegistry:
    """按唯一名称注册并解析技能。"""

    def __init__(self) -> None:
        self._items: dict[str, SkillSpec] = {}

    def register(self, spec: SkillSpec) -> None:
        if spec.name in self._items:
            raise AppException(ResponseCode.SKILL_ALREADY_REGISTERED)
        self._items[spec.name] = spec

    def get(self, name: str) -> SkillSpec:
        try:
            return self._items[name]
        except KeyError as error:
            raise AppException(
                ResponseCode.SKILL_NOT_FOUND,
                data={"name": name},
            ) from error

    def resolve(self, names: tuple[str, ...]) -> list[SkillSpec]:
        return [self.get(name) for name in names]
