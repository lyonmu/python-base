import unittest

from pydantic import ValidationError

from python_base.common.codes import ResponseCode
from python_base.common.exceptions import AppException
from python_base.skills.models import SkillSpec
from python_base.skills.registry import SkillRegistry


def make_skill(name: str) -> SkillSpec:
    return SkillSpec(
        name=name,
        description=f"{name} skill",
        instructions=f"Use {name}",
        tool_names=("search",),
        mcp_names=("filesystem",),
    )


class SkillSpecTest(unittest.TestCase):
    def test_references_default_to_empty_tuples(self):
        spec = SkillSpec(
            name="research",
            description="research skill",
            instructions="Use research",
        )

        self.assertEqual(spec.tool_names, ())
        self.assertEqual(spec.mcp_names, ())

    def test_skill_spec_is_frozen(self):
        spec = make_skill("research")

        with self.assertRaises(ValidationError):
            spec.name = "writing"

    def test_name_must_match_registry_name_format(self):
        for name in ("", "Research", "1research", "research.skill"):
            with self.subTest(name=name), self.assertRaises(ValidationError):
                make_skill(name)


class SkillRegistryTest(unittest.TestCase):
    def test_register_get_and_resolve_preserve_requested_order(self):
        registry = SkillRegistry()
        research = make_skill("research")
        writing = make_skill("technical-writing")
        registry.register(research)
        registry.register(writing)

        self.assertIs(registry.get("research"), research)
        self.assertEqual(
            [
                item.name
                for item in registry.resolve(("technical-writing", "research"))
            ],
            ["technical-writing", "research"],
        )

    def test_duplicate_name_fails_with_explicit_code(self):
        registry = SkillRegistry()
        registry.register(make_skill("research"))

        with self.assertRaises(AppException) as context:
            registry.register(make_skill("research"))

        self.assertIs(
            context.exception.response_code,
            ResponseCode.SKILL_ALREADY_REGISTERED,
        )
        self.assertEqual(context.exception.response_code.code, 112002)

    def test_missing_name_fails_with_explicit_code_and_name(self):
        registry = SkillRegistry()

        with self.assertRaises(AppException) as context:
            registry.get("missing")

        self.assertIs(context.exception.response_code, ResponseCode.SKILL_NOT_FOUND)
        self.assertEqual(context.exception.response_code.code, 112001)
        self.assertEqual(context.exception.data, {"name": "missing"})


if __name__ == "__main__":
    unittest.main()
