import io
import json
import logging
import unittest
from contextlib import redirect_stderr
from uuid import UUID

import structlog

from python_base.common.ids import IdGenerator
from python_base.common.logging import LoggingManager
from python_base.config.models import LoggingSettings


class IdGeneratorTest(unittest.TestCase):
    def test_new_returns_uuid4(self):
        self.assertEqual(UUID(IdGenerator().new()).version, 4)

    def test_valid_request_id_is_normalized(self):
        value = "550E8400-E29B-41D4-A716-446655440000"

        self.assertEqual(
            IdGenerator().normalize(value),
            "550e8400-e29b-41d4-a716-446655440000",
        )

    def test_invalid_request_id_is_replaced(self):
        generated = IdGenerator().normalize("not-a-uuid")

        self.assertEqual(UUID(generated).version, 4)
        self.assertNotEqual(generated, "not-a-uuid")

    def test_non_uuid4_request_id_is_replaced_with_uuid4(self):
        uuid5_value = "886313e1-3b8a-5372-9b90-0c9aee199e5d"

        generated = IdGenerator().normalize(uuid5_value)

        self.assertEqual(UUID(generated).version, 4)
        self.assertNotEqual(generated, uuid5_value)


class LoggingManagerTest(unittest.TestCase):
    def tearDown(self):
        logging.getLogger().handlers.clear()
        for name in ("uvicorn", "uvicorn.error", "uvicorn.access"):
            logger = logging.getLogger(name)
            logger.handlers.clear()
            logger.propagate = True
        structlog.reset_defaults()

    def test_production_logging_renders_structured_json(self):
        stream = io.StringIO()
        with redirect_stderr(stream):
            LoggingManager.configure(LoggingSettings(level="INFO", json_output=True))
            structlog.get_logger("test").info("started", component="api")

        event = json.loads(stream.getvalue())
        self.assertEqual(event["event"], "started")
        self.assertEqual(event["component"], "api")
        self.assertEqual(event["level"], "info")
        self.assertIn("timestamp", event)

    def test_development_logging_uses_console_renderer(self):
        stream = io.StringIO()
        with redirect_stderr(stream):
            LoggingManager.configure(LoggingSettings(level="DEBUG", json_output=False))
            structlog.get_logger("test").info("console-event")

        self.assertIn("console-event", stream.getvalue())

    def test_stdlib_and_uvicorn_logs_use_the_same_formatter(self):
        stream = io.StringIO()
        with redirect_stderr(stream):
            LoggingManager.configure(LoggingSettings(level="INFO", json_output=True))
            logging.getLogger("application").info("application-event")
            logging.getLogger("uvicorn.error").warning("uvicorn-event")

        events = [json.loads(line) for line in stream.getvalue().splitlines()]
        self.assertEqual(
            [(event["event"], event["level"]) for event in events],
            [("application-event", "info"), ("uvicorn-event", "warning")],
        )

    def test_repeated_configuration_does_not_stack_handlers(self):
        stream = io.StringIO()
        with redirect_stderr(stream):
            settings = LoggingSettings(level="INFO", json_output=True)
            LoggingManager.configure(settings)
            LoggingManager.configure(settings)
            logging.getLogger("application").info("once")

        self.assertEqual(len(logging.getLogger().handlers), 1)
        self.assertEqual(len(stream.getvalue().splitlines()), 1)


if __name__ == "__main__":
    unittest.main()
