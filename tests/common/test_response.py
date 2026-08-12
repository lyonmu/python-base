import unittest

from python_base.api.response import ApiResponse
from python_base.common.codes import ResponseCode
from python_base.common.exceptions import AppException


class ResponseContractTest(unittest.TestCase):
    def test_success_envelope(self):
        response = ApiResponse[dict[str, str]].success({"service": "python-base"})

        self.assertEqual(
            response.model_dump(),
            {
                "code": 100000,
                "data": {"service": "python-base"},
                "message": "success",
            },
        )

    def test_success_envelope_allows_no_data(self):
        response = ApiResponse[dict[str, str]].success()

        self.assertEqual(
            response.model_dump(),
            {"code": 100000, "data": None, "message": "success"},
        )

    def test_failure_envelope_uses_response_code_defaults(self):
        response = ApiResponse[dict[str, str]].failure(
            ResponseCode.AGENT_NOT_FOUND,
            {"agent_id": "missing"},
        )

        self.assertEqual(
            response.model_dump(),
            {
                "code": 110001,
                "data": {"agent_id": "missing"},
                "message": "agent not found",
            },
        )

    def test_failure_envelope_allows_message_override(self):
        response = ApiResponse[None].failure(
            ResponseCode.INVALID_REQUEST,
            message="agent_id is required",
        )

        self.assertEqual(
            response.model_dump(),
            {"code": 100001, "data": None, "message": "agent_id is required"},
        )

    def test_every_code_matches_the_business_code_catalog(self):
        expected = {
            "SUCCESS": (100000, "success"),
            "INVALID_REQUEST": (100001, "invalid request"),
            "ROUTE_NOT_FOUND": (100002, "route not found"),
            "METHOD_NOT_ALLOWED": (100003, "method not allowed"),
            "INTERNAL_ERROR": (100999, "internal server error"),
            "RESOURCE_NOT_CONFIGURED": (102001, "resource not configured"),
            "AGENT_NOT_FOUND": (110001, "agent not found"),
            "AGENT_ALREADY_REGISTERED": (110002, "agent already registered"),
            "AGENT_RESULT_IDENTITY_MISMATCH": (
                110003,
                "agent result identity mismatch",
            ),
            "MCP_NOT_FOUND": (111001, "mcp not found"),
            "MCP_ALREADY_REGISTERED": (111002, "mcp already registered"),
            "SKILL_NOT_FOUND": (112001, "skill not found"),
            "SKILL_ALREADY_REGISTERED": (112002, "skill already registered"),
            "TOOL_NOT_FOUND": (113001, "tool not found"),
            "TOOL_ALREADY_REGISTERED": (113002, "tool already registered"),
            "ALERT_QUEUE_NOT_CONFIGURED": (114001, "alert queue not configured"),
            "ALERT_ENQUEUE_FAILED": (114002, "alert enqueue failed"),
            "CHANNEL_NOT_FOUND": (115001, "channel not found"),
            "CHANNEL_ALREADY_REGISTERED": (115002, "channel already registered"),
            "WEBHOOK_SOURCE_NOT_FOUND": (116001, "webhook source not found"),
            "WEBHOOK_SOURCE_ALREADY_REGISTERED": (
                116002,
                "webhook source already registered",
            ),
            "RECORD_SUBMIT_FAILED": (117001, "record submit failed"),
        }

        actual = {item.name: (item.code, item.message) for item in ResponseCode}

        self.assertEqual(actual, expected)

    def test_every_code_is_six_digits(self):
        self.assertTrue(all(100000 <= item.code <= 999999 for item in ResponseCode))

    def test_app_exception_exposes_only_business_error_context(self):
        error = AppException(
            ResponseCode.RECORD_SUBMIT_FAILED,
            data={"record_id": "record-1"},
            message="record backend unavailable",
        )

        self.assertIs(error.response_code, ResponseCode.RECORD_SUBMIT_FAILED)
        self.assertEqual(error.data, {"record_id": "record-1"})
        self.assertEqual(error.message, "record backend unavailable")
        self.assertEqual(str(error), "record backend unavailable")

    def test_app_exception_uses_response_code_message_by_default(self):
        error = AppException(ResponseCode.CHANNEL_NOT_FOUND)

        self.assertIsNone(error.data)
        self.assertEqual(error.message, "channel not found")
        self.assertEqual(str(error), "channel not found")


if __name__ == "__main__":
    unittest.main()
