import subprocess
import sys
import unittest

from tests.logging_state import (
    DISCOVERY_LOGGING_STATE,
    restore_logging_state,
)


class MainModuleTest(unittest.TestCase):
    def setUp(self):
        restore_logging_state(DISCOVERY_LOGGING_STATE)

    def tearDown(self):
        restore_logging_state(DISCOVERY_LOGGING_STATE)

    def test_import_preserves_process_logging_state(self):
        script = """
from tests.logging_state import capture_logging_state
before = capture_logging_state()
import python_base.main
after = capture_logging_state()
assert after == before, (before, after)
"""
        completed = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True,
            text=True,
        )

        self.assertEqual(completed.returncode, 0, completed.stderr)

    def test_module_exposes_app_without_starting_or_connecting(self):
        script = """
from unittest.mock import patch
from fastapi import FastAPI

with (
    patch("uvicorn.run") as run,
    patch("redis.asyncio.Redis.from_url") as create_redis,
    patch("python_base.common.resources.create_async_engine") as create_engine,
    patch("socket.socket.bind") as bind,
):
    import python_base.main as main_module

assert isinstance(main_module.app, FastAPI)
run.assert_not_called()
create_redis.assert_not_called()
create_engine.assert_not_called()
bind.assert_not_called()
"""
        completed = subprocess.run(
            [sys.executable, "-c", script],
            capture_output=True,
            text=True,
        )

        self.assertEqual(completed.returncode, 0, completed.stderr)


if __name__ == "__main__":
    unittest.main()
