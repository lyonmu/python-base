from pydantic import BaseModel, ConfigDict, Field


class MCPServerSpec(BaseModel):
    """描述可注册到 Agent 的 MCP 服务。"""

    model_config = ConfigDict(frozen=True)

    name: str = Field(min_length=1, pattern=r"^[a-z][a-z0-9_-]*$")
    endpoint: str
    enabled: bool = True
