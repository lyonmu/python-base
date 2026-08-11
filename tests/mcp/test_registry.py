import unittest

from pydantic import ValidationError

from python_base.common.codes import ResponseCode
from python_base.common.exceptions import AppException
from python_base.mcp.models import MCPServerSpec
from python_base.mcp.registry import MCPRegistry


def make_mcp(name: str) -> MCPServerSpec:
    return MCPServerSpec(name=name, endpoint=f"https://{name}.example.com")


class MCPServerSpecTest(unittest.TestCase):
    def test_enabled_defaults_to_true(self):
        self.assertTrue(make_mcp("filesystem").enabled)

    def test_mcp_server_spec_is_frozen(self):
        spec = make_mcp("filesystem")

        with self.assertRaises(ValidationError):
            spec.name = "search"

    def test_name_must_match_registry_name_format(self):
        for name in ("", "Search", "1search", "search.api"):
            with self.subTest(name=name), self.assertRaises(ValidationError):
                make_mcp(name)


class MCPRegistryTest(unittest.TestCase):
    def test_register_get_and_resolve_preserve_requested_order(self):
        registry = MCPRegistry()
        filesystem = make_mcp("filesystem")
        search = make_mcp("web-search")
        registry.register(filesystem)
        registry.register(search)

        self.assertIs(registry.get("filesystem"), filesystem)
        self.assertEqual(
            [item.name for item in registry.resolve(("web-search", "filesystem"))],
            ["web-search", "filesystem"],
        )

    def test_duplicate_name_fails_with_explicit_code(self):
        registry = MCPRegistry()
        registry.register(make_mcp("filesystem"))

        with self.assertRaises(AppException) as context:
            registry.register(make_mcp("filesystem"))

        self.assertIs(
            context.exception.response_code,
            ResponseCode.MCP_ALREADY_REGISTERED,
        )
        self.assertEqual(context.exception.response_code.code, 111002)

    def test_missing_name_fails_with_explicit_code_and_name(self):
        registry = MCPRegistry()

        with self.assertRaises(AppException) as context:
            registry.get("missing")

        self.assertIs(context.exception.response_code, ResponseCode.MCP_NOT_FOUND)
        self.assertEqual(context.exception.response_code.code, 111001)
        self.assertEqual(context.exception.data, {"name": "missing"})


if __name__ == "__main__":
    unittest.main()
