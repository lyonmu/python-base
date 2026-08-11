import unittest
from unittest.mock import patch

from python_base.cli import main
from tests.logging_state import capture_logging_state, restore_logging_state


class CliTest(unittest.TestCase):
    def setUp(self):
        self.logging_state = capture_logging_state()

    def tearDown(self):
        restore_logging_state(self.logging_state)

    @patch("python_base.cli.uvicorn.run")
    def test_cli_passes_server_settings(self, mock_run):
        """CLI 将服务配置传给 Uvicorn，并禁用其默认日志配置。"""
        main(
            [
                "--server.host",
                "0.0.0.0",
                "--server.port",
                "9000",
                "--logging.level",
                "INFO",
            ]
        )

        mock_run.assert_called_once()
        self.assertEqual(mock_run.call_args.kwargs["host"], "0.0.0.0")
        self.assertEqual(mock_run.call_args.kwargs["port"], 9000)
        self.assertEqual(mock_run.call_args.kwargs["log_level"], "info")
        self.assertIsNone(mock_run.call_args.kwargs["log_config"])


if __name__ == "__main__":
    unittest.main()
