from python_base.channels.models import ChannelSpec
from python_base.common.codes import ResponseCode
from python_base.common.exceptions import AppException


class ChannelRegistry:
    """按唯一名称注册并查找 Channel。"""

    def __init__(self) -> None:
        self._items: dict[str, ChannelSpec] = {}

    def register(self, spec: ChannelSpec) -> None:
        if spec.name in self._items:
            raise AppException(ResponseCode.CHANNEL_ALREADY_REGISTERED)
        self._items[spec.name] = spec

    def get(self, name: str) -> ChannelSpec:
        try:
            return self._items[name]
        except KeyError as error:
            raise AppException(
                ResponseCode.CHANNEL_NOT_FOUND,
                data={"name": name},
            ) from error
