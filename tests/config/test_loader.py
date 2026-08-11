import os
import unittest
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from pydantic import ValidationError

from python_base.config.loader import (
    SettingsLoader,
    _clear_settings_cache,
    get_settings,
)
from python_base.config.models import AppSettings


class SettingsLoaderTest(unittest.TestCase):
    def test_route_prefix_is_normalized(self):
        settings = AppSettings(api={"route_prefix": "/internal/"})

        self.assertEqual(settings.api.route_prefix, "/internal")

    def test_root_and_versioned_route_prefixes_are_rejected(self):
        for prefix in ("/", "v1", "/internal/v2"):
            with self.subTest(prefix=prefix), self.assertRaises(ValidationError):
                AppSettings(api={"route_prefix": prefix})

    def test_settings_are_immutable(self):
        settings = AppSettings()

        with self.assertRaises(ValidationError):
            settings.server = settings.server
        with self.assertRaises(ValidationError):
            settings.server.port = 9000

    def test_timeout_and_concurrency_values_must_be_positive(self):
        sections = ("agent", "alert", "channel", "record")
        for section in sections:
            with self.subTest(section=section, field="timeout_seconds"):
                with self.assertRaises(ValidationError):
                    AppSettings(**{section: {"timeout_seconds": 0}})
            with self.subTest(section=section, field="max_concurrency"):
                with self.assertRaises(ValidationError):
                    AppSettings(**{section: {"max_concurrency": 0}})

    def test_safe_defaults_and_secret_redaction(self):
        defaults = AppSettings()
        settings = AppSettings(
            redis={"url": "redis://user:password@localhost:6379/0"},
            database={
                "mysql": {
                    "url": "mysql+asyncmy://user:password@localhost/app"
                }
            },
        )

        self.assertEqual(defaults.server.host, "127.0.0.1")
        self.assertEqual(defaults.server.port, 8000)
        self.assertEqual(defaults.logging.level, "DEBUG")
        self.assertFalse(defaults.logging.json_output)
        self.assertFalse(defaults.redis.enabled)
        self.assertFalse(defaults.database.mysql.enabled)
        self.assertTrue(defaults.database.sqlite.enabled)
        self.assertEqual(
            defaults.database.sqlite.url.get_secret_value(),
            "sqlite+aiosqlite:///./python_base.db",
        )
        self.assertEqual(defaults.agent.model_reference, "")
        self.assertNotIn("password", repr(settings.redis.url))
        self.assertNotIn("password", repr(settings.database.mysql.url))

    def test_mysql_and_sqlite_have_independent_settings(self):
        settings = AppSettings(
            database={
                "mysql": {
                    "enabled": True,
                    "url": "mysql+asyncmy://user:password@localhost/app",
                    "pool_size": 8,
                    "max_overflow": 4,
                },
                "sqlite": {
                    "enabled": True,
                    "url": "sqlite+aiosqlite:///./local.db",
                    "pool_size": 2,
                    "max_overflow": 1,
                },
            }
        )

        self.assertTrue(settings.database.mysql.enabled)
        self.assertTrue(settings.database.sqlite.enabled)
        self.assertEqual(settings.database.mysql.pool_size, 8)
        self.assertEqual(settings.database.sqlite.max_overflow, 1)

    def test_get_settings_caches_the_configuration_snapshot(self):
        _clear_settings_cache()
        self.addCleanup(_clear_settings_cache)

        first = get_settings()
        second = get_settings()

        self.assertIs(first, second)

    def test_cli_overrides_environment_and_yaml(self):
        with TemporaryDirectory() as directory:
            path = Path(directory, "config.yaml")
            path.write_text("server:\n  port: 7000\n", encoding="utf-8")
            with patch.dict(
                os.environ, {"PYTHON_BASE_SERVER__PORT": "7001"}, clear=False
            ):
                settings = SettingsLoader().load(
                    ["--config-file", str(path), "--server.port", "7002"]
                )

        self.assertEqual(settings.server.port, 7002)

    def test_higher_priority_sources_preserve_other_nested_values(self):
        with TemporaryDirectory() as directory:
            path = Path(directory, "config.yaml")
            path.write_text(
                "server:\n  host: 0.0.0.0\n  port: 7000\n", encoding="utf-8"
            )
            with patch.dict(
                os.environ, {"PYTHON_BASE_SERVER__PORT": "7001"}, clear=False
            ):
                settings = SettingsLoader().load(["--config-file", str(path)])

        self.assertEqual(settings.server.host, "0.0.0.0")
        self.assertEqual(settings.server.port, 7001)

    def test_database_sources_merge_independent_mysql_and_sqlite_values(self):
        with TemporaryDirectory() as directory:
            path = Path(directory, "database.yaml")
            path.write_text(
                "database:\n"
                "  mysql:\n"
                "    enabled: false\n"
                "    pool_size: 3\n"
                "  sqlite:\n"
                "    enabled: true\n"
                "    url: sqlite+aiosqlite:///./yaml.db\n",
                encoding="utf-8",
            )
            with patch.dict(
                os.environ,
                {"PYTHON_BASE_DATABASE__MYSQL__ENABLED": "true"},
                clear=False,
            ):
                settings = SettingsLoader().load(
                    [
                        "--config-file",
                        str(path),
                        "--database.mysql.pool-size",
                        "9",
                    ]
                )

        self.assertTrue(settings.database.mysql.enabled)
        self.assertEqual(settings.database.mysql.pool_size, 9)
        self.assertTrue(settings.database.sqlite.enabled)
        self.assertEqual(
            settings.database.sqlite.url.get_secret_value(),
            "sqlite+aiosqlite:///./yaml.db",
        )

    def test_environment_selects_yaml_file_without_reading_default_path(self):
        with TemporaryDirectory() as directory:
            selected = Path(directory, "selected.yaml")
            selected.write_text("server:\n  port: 8123\n", encoding="utf-8")
            with (
                patch.dict(
                    os.environ,
                    {"PYTHON_BASE_CONFIG_FILE": str(selected)},
                    clear=True,
                ),
                patch.object(Path, "is_file", autospec=True) as is_file,
            ):
                is_file.side_effect = lambda path: path == selected
                settings = SettingsLoader().load()

        self.assertEqual(settings.server.port, 8123)
        self.assertEqual(is_file.call_args.args[0], selected)


if __name__ == "__main__":
    unittest.main()
