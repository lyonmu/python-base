import unittest
from dataclasses import FrozenInstanceError
from typing import Any

from pydantic import BaseModel

from python_base.common.codes import ResponseCode
from python_base.common.exceptions import AppException
from python_base.tools.models import ToolSpec
from python_base.tools.registry import ToolRegistry


class ToolInput(BaseModel):
    query: str


async def handle_tool(query: str) -> Any:
    return query


def make_tool(name: str) -> ToolSpec:
    return ToolSpec(
        name=name,
        description=f"{name} tool",
        input_model=ToolInput,
        handler=handle_tool,
    )


class ToolSpecTest(unittest.TestCase):
    def test_tool_spec_is_frozen(self):
        spec = make_tool("search")

        with self.assertRaises(FrozenInstanceError):
            spec.name = "read"


class ToolRegistryTest(unittest.TestCase):
    def test_register_and_resolve_preserves_requested_order(self):
        registry = ToolRegistry()
        registry.register(make_tool("search"))
        registry.register(make_tool("read"))

        resolved = registry.resolve(("read", "search"))

        self.assertEqual([item.name for item in resolved], ["read", "search"])

    def test_duplicate_name_fails_with_explicit_code(self):
        registry = ToolRegistry()
        registry.register(make_tool("search"))

        with self.assertRaises(AppException) as context:
            registry.register(make_tool("search"))

        self.assertIs(
            context.exception.response_code,
            ResponseCode.TOOL_ALREADY_REGISTERED,
        )

    def test_missing_name_fails_with_explicit_code_and_name(self):
        registry = ToolRegistry()

        with self.assertRaises(AppException) as context:
            registry.get("missing")

        self.assertIs(context.exception.response_code, ResponseCode.TOOL_NOT_FOUND)
        self.assertEqual(context.exception.data, {"name": "missing"})


if __name__ == "__main__":
    unittest.main()
