from uuid import UUID, uuid4


class IdGenerator:
    """生成并校验用于请求和任务关联的 UUID4。"""

    def new(self) -> str:
        """生成新的 UUID4 字符串。"""
        return str(uuid4())

    def normalize(self, value: str | None) -> str:
        """返回规范化 UUID；缺失或非法输入使用新 UUID4 替代。"""
        if value is not None:
            try:
                return str(UUID(value))
            except ValueError:
                pass
        return self.new()
