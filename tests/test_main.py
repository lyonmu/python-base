import importlib
import unittest
from unittest.mock import patch

from fastapi import FastAPI

from tests.logging_state import capture_logging_state, restore_logging_state


class MainModuleTest(unittest.TestCase):
    def setUp(self):
        self.logging_state = capture_logging_state()

    def tearDown(self):
        restore_logging_state(self.logging_state)

    def test_module_exposes_app_without_starting_or_connecting(self):
        import python_base.main as main_module

        with (
            patch("uvicorn.run") as run,
            patch("redis.asyncio.Redis.from_url") as create_redis,
            patch(
                "python_base.common.resources.create_async_engine"
            ) as create_engine,
        ):
            reloaded = importlib.reload(main_module)

        self.assertIsInstance(reloaded.app, FastAPI)
        run.assert_not_called()
        create_redis.assert_not_called()
        create_engine.assert_not_called()


if __name__ == "__main__":
    unittest.main()
