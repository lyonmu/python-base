import io
import json
import unittest
from contextlib import redirect_stderr
from unittest.mock import AsyncMock, Mock, patch
from uuid import UUID

from python_base.api.response import ApiResponse
from python_base.common.codes import ResponseCode
from python_base.common.exceptions import AppException
from python_base.config.models import AppSettings
from python_base.router.v1.root import router as v1_router
from tests.asgi import AsgiResponse, asgi_request
from tests.logging_state import (
    DISCOVERY_LOGGING_STATE,
    restore_logging_state,
)

from python_base.application import create_app


TEST_SETTINGS = AppSettings(
    app={"name": "test-service", "version": "1.2.3", "environment": "test"},
    logging={"level": "CRITICAL", "json_output": True},
)


class ApplicationTest(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        restore_logging_state(DISCOVERY_LOGGING_STATE)

    def tearDown(self):
        restore_logging_state(DISCOVERY_LOGGING_STATE)

    def assert_error_response(
        self,
        response: AsgiResponse,
        code: int,
        data=None,
        message: str | None = None,
    ) -> None:
        payload = response.json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(payload), {"code", "data", "message"})
        self.assertEqual(payload["code"], code)
        self.assertEqual(payload["data"], data)
        if message is not None:
            self.assertEqual(payload["message"], message)

    async def test_health_uses_unified_response_without_api_prefix(self):
        response = await asgi_request(create_app(TEST_SETTINGS), "GET", "/health")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(
            response.json(),
            {
                "code": 100000,
                "data": {
                    "service": "test-service",
                    "version": "1.2.3",
                    "healthy": True,
                },
                "message": "success",
            },
        )

    async def test_app_exception_preserves_safe_business_context(self):
        app = create_app(TEST_SETTINGS)

        @app.get("/business-error")
        async def business_error():
            raise AppException(
                ResponseCode.AGENT_NOT_FOUND,
                data={"agent_id": "missing"},
                message="requested agent is unavailable",
            )

        response = await asgi_request(app, "GET", "/business-error")

        self.assert_error_response(
            response,
            110001,
            {"agent_id": "missing"},
            "requested agent is unavailable",
        )

    async def test_unknown_route_is_business_error(self):
        response = await asgi_request(create_app(TEST_SETTINGS), "GET", "/missing")

        self.assert_error_response(response, 100002, message="route not found")

    async def test_documentation_routes_are_disabled_business_errors(self):
        app = create_app(TEST_SETTINGS)

        for path in ("/openapi.json", "/docs", "/redoc"):
            with self.subTest(path=path):
                response = await asgi_request(app, "GET", path)
                self.assert_error_response(
                    response,
                    100002,
                    message="route not found",
                )

    async def test_method_not_allowed_is_business_error(self):
        response = await asgi_request(create_app(TEST_SETTINGS), "POST", "/health")

        self.assert_error_response(response, 100003, message="method not allowed")

    async def test_validation_error_is_business_error(self):
        app = create_app(TEST_SETTINGS)

        @app.get("/validate/{value}")
        async def validate(value: int):
            return ApiResponse[int].success(value)

        response = await asgi_request(app, "GET", "/validate/not-an-integer")

        self.assertEqual(response.status_code, 200)
        self.assertEqual(set(response.json()), {"code", "data", "message"})
        self.assertEqual(response.json()["code"], 100001)
        self.assertEqual(response.json()["message"], "invalid request")
        self.assertEqual(response.json()["data"][0]["loc"], ["path", "value"])

    async def test_unknown_exception_returns_only_request_id(self):
        stream = io.StringIO()
        settings = AppSettings(
            app=TEST_SETTINGS.app,
            logging={"level": "ERROR", "json_output": True},
        )
        with redirect_stderr(stream):
            app = create_app(settings)

            @app.get("/unexpected")
            async def unexpected():
                raise RuntimeError("database password must not leak")

            async with app.router.lifespan_context(app):
                response = await asgi_request(
                    app,
                    "GET",
                    "/unexpected",
                    raise_app_exceptions=False,
                )

        payload = response.json()
        event = json.loads(stream.getvalue())
        self.assert_error_response(
            response,
            100999,
            {"request_id": response.headers["x-request-id"]},
            "internal server error",
        )
        self.assertEqual(set(payload["data"]), {"request_id"})
        UUID(payload["data"]["request_id"])
        self.assertEqual(event["event"], "unhandled_application_exception")
        self.assertEqual(event["request_id"], payload["data"]["request_id"])
        self.assertEqual(response.headers["x-request-id"], event["request_id"])
        self.assertNotIn("database password", response.body.decode())

    async def test_v1_uses_configured_prefix_and_v2_is_absent(self):
        existing_routes = list(v1_router.routes)

        async def probe():
            return ApiResponse[str].success("v1")

        v1_router.add_api_route("/probe", probe, methods=["GET"])
        try:
            settings = AppSettings.model_validate(
                {**TEST_SETTINGS.model_dump(), "api": {"route_prefix": "/custom"}}
            )
            app = create_app(settings)

            v1_response = await asgi_request(app, "GET", "/custom/v1/probe")
            old_prefix_response = await asgi_request(app, "GET", "/api/v1/probe")
            v2_response = await asgi_request(app, "GET", "/custom/v2/probe")
        finally:
            v1_router.routes[:] = existing_routes

        self.assertEqual(v1_response.json()["code"], 100000)
        self.assert_error_response(old_prefix_response, 100002)
        self.assert_error_response(v2_response, 100002)

    async def test_lifespan_configures_on_entry_and_closes_on_exit(self):
        configure = Mock()
        close = AsyncMock()
        with (
            patch("python_base.application.resources.configure", configure),
            patch("python_base.application.resources.close", close),
        ):
            app = create_app(TEST_SETTINGS)
            configure.assert_not_called()
            close.assert_not_awaited()

            async with app.router.lifespan_context(app):
                configure.assert_called_once_with(TEST_SETTINGS)
                close.assert_not_awaited()

        close.assert_awaited_once_with()


if __name__ == "__main__":
    unittest.main()
