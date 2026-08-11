import unittest
from uuid import UUID, uuid4

from fastapi import FastAPI
from structlog.contextvars import get_contextvars

from python_base.api.middleware import RequestContextMiddleware
from tests.asgi import asgi_request


def create_test_app() -> FastAPI:
    app = FastAPI()
    app.add_middleware(RequestContextMiddleware)

    @app.get("/test-context")
    async def test_context() -> dict[str, str]:
        return {"request_id": get_contextvars()["request_id"]}

    return app


class RequestContextTest(unittest.IsolatedAsyncioTestCase):
    async def test_response_echoes_valid_request_id(self):
        request_id = str(uuid4())

        response = await asgi_request(
            create_test_app(),
            "GET",
            "/test-context",
            headers={"x-request-id": request_id},
        )

        self.assertEqual(response.headers["x-request-id"], request_id)
        self.assertEqual(response.json(), {"request_id": request_id})

    async def test_invalid_request_id_is_replaced(self):
        response = await asgi_request(
            create_test_app(),
            "GET",
            "/test-context",
            headers={"x-request-id": "not-a-uuid"},
        )

        generated = response.headers["x-request-id"]
        UUID(generated)
        self.assertNotEqual(generated, "not-a-uuid")
        self.assertEqual(response.json(), {"request_id": generated})

    async def test_request_context_is_cleared_after_response(self):
        await asgi_request(create_test_app(), "GET", "/test-context")

        self.assertEqual(get_contextvars(), {})


if __name__ == "__main__":
    unittest.main()
