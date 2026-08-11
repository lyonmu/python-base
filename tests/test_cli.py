import subprocess
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from tests.logging_state import (
    DISCOVERY_LOGGING_STATE,
    restore_logging_state,
)


class CliTest(unittest.TestCase):
    def setUp(self):
        restore_logging_state(DISCOVERY_LOGGING_STATE)

    def tearDown(self):
        restore_logging_state(DISCOVERY_LOGGING_STATE)

    @patch("python_base.cli.uvicorn.run")
    def test_cli_passes_server_settings(self, mock_run):
        """CLI 将服务配置传给 Uvicorn，并禁用其默认日志配置。"""
        from python_base.cli import main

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

    def test_explicit_config_is_loaded_before_application_import(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "config.yaml").write_text("app: [", encoding="utf-8")
            valid_config = root / "valid.yaml"
            valid_config.write_text("{}\n", encoding="utf-8")
            script = f"""
from unittest.mock import patch
from python_base.cli import main
with patch("python_base.cli.uvicorn.run") as run:
    main(["--config-file", {str(valid_config)!r}])
run.assert_called_once()
"""
            completed = subprocess.run(
                [sys.executable, "-c", script],
                cwd=root,
                capture_output=True,
                text=True,
            )

        self.assertEqual(completed.returncode, 0, completed.stderr)


if __name__ == "__main__":
    unittest.main()
