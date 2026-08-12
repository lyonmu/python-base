from enum import Enum


class ResponseCode(Enum):
    """定义服务统一使用的业务码及默认消息。"""

    SUCCESS = (100000, "success")
    INVALID_REQUEST = (100001, "invalid request")
    ROUTE_NOT_FOUND = (100002, "route not found")
    METHOD_NOT_ALLOWED = (100003, "method not allowed")
    INTERNAL_ERROR = (100999, "internal server error")
    RESOURCE_NOT_CONFIGURED = (102001, "resource not configured")
    AGENT_NOT_FOUND = (110001, "agent not found")
    AGENT_ALREADY_REGISTERED = (110002, "agent already registered")
    AGENT_RESULT_IDENTITY_MISMATCH = (110003, "agent result identity mismatch")
    MCP_NOT_FOUND = (111001, "mcp not found")
    MCP_ALREADY_REGISTERED = (111002, "mcp already registered")
    SKILL_NOT_FOUND = (112001, "skill not found")
    SKILL_ALREADY_REGISTERED = (112002, "skill already registered")
    TOOL_NOT_FOUND = (113001, "tool not found")
    TOOL_ALREADY_REGISTERED = (113002, "tool already registered")
    ALERT_QUEUE_NOT_CONFIGURED = (114001, "alert queue not configured")
    ALERT_ENQUEUE_FAILED = (114002, "alert enqueue failed")
    CHANNEL_NOT_FOUND = (115001, "channel not found")
    CHANNEL_ALREADY_REGISTERED = (115002, "channel already registered")
    WEBHOOK_SOURCE_NOT_FOUND = (116001, "webhook source not found")
    WEBHOOK_SOURCE_ALREADY_REGISTERED = (116002, "webhook source already registered")
    RECORD_SUBMIT_FAILED = (117001, "record submit failed")

    def __init__(self, code: int, message: str) -> None:
        """保存业务码及其默认对外消息。"""
        self.code = code
        self.message = message
