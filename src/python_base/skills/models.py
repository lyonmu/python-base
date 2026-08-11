from pydantic import BaseModel, ConfigDict, Field


class SkillSpec(BaseModel):
    """描述可注册到 Agent 的技能。"""

    model_config = ConfigDict(frozen=True)

    name: str = Field(min_length=1, pattern=r"^[a-z][a-z0-9_-]*$")
    description: str
    instructions: str
    tool_names: tuple[str, ...] = ()
    mcp_names: tuple[str, ...] = ()
