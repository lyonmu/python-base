import unittest
from dataclasses import FrozenInstanceError
from uuid import UUID

from python_base.alerts.models import Alert
from python_base.alerts.normalizer import AlertNormalizer
from python_base.application import AlertDependencies, create_app
from python_base.common.ids import IdGenerator
from python_base.config.models import AppSettings
from python_base.webhooks.models import AlertDraft, WebhookEnvelope
from python_base.webhooks.registry import WebhookAdapterRegistry
from tests.asgi import AsgiResponse, asgi_request


TEST_SETTINGS = AppSettings(
    app={"name": "test-service", "version": "1.2.3", "environment": "test"},
    logging={"level": "CRITICAL", "json_output": True},
)


class MonitorAdapter:
    def decode(self, envelope: WebhookEnvelope) -> AlertDraft:
        return AlertDraft(
            source=envelope.source,
            title=envelope.payload["title"],
            severity=envelope.payload["severity"],
            payload=envelope.payload,
        )


class InvalidAdapter:
    def decode(self, envelope: WebhookEnvelope) -> AlertDraft:
        return {"source": envelope.source}  # type: ignore[return-value]


class FakeQueue:
    def __init__(self, error: Exception | None = None) -> None:
        self.enqueued: list[Alert] = []
        self.error = error

    async def enqueue(self, alert: Alert) -> None:
        if self.error is not None:
            raise self.error
        self.enqueued.append(alert)

    async def get(self) -> Alert:
        raise NotImplementedError

    async def acknowledge(self, alert_id: str) -> None:
        raise NotImplementedError

    async def reject(self, alert_id: str, reason: str) -> None:
        raise NotImplementedError


def make_alert_dependencies(
    queue: FakeQueue | None,
    adapter: object = MonitorAdapter(),
) -> AlertDependencies:
    registry = WebhookAdapterRegistry()
    registry.register("monitor", adapter)  # type: ignore[arg-type]
    return AlertDependencies(
        adapters=registry,
        normalizer=AlertNormalizer(IdGenerator()),
        queue=queue,
    )


class AlertEndpointTest(unittest.IsolatedAsyncioTestCase):
    def assert_error_response(self, response: AsgiResponse, code: int) -> None:
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json()["code"], code)

    async def test_enqueue_success_returns_receipt_without_status(self):
        queue = FakeQueue()
        app = create_app(
            TEST_SETTINGS,
            alert_dependencies=make_alert_dependencies(queue),
        )

        response = await asgi_request(
            app,
            "POST",
            "/api/v1/alerts",
            json_body={
                "source": "monitor",
                "payload": {"title": "CPU", "severity": "critical"},
            },
            headers={"X-Request-ID": "1d6ce0a5-538a-4a7b-9909-41b90ea8629d"},
        )

        payload = response.json()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(payload["code"], 100000)
        self.assertEqual(set(payload["data"]), {"alert_id"})
        self.assertEqual(len(queue.enqueued), 1)
        self.assertEqual(queue.enqueued[0].alert_id, payload["data"]["alert_id"])
        self.assertEqual(
            queue.enqueued[0].request_id,
            "1d6ce0a5-538a-4a7b-9909-41b90ea8629d",
        )

    async def test_generated_request_id_matches_enqueued_alert_and_response(self):
        queue = FakeQueue()
        response = await asgi_request(
            create_app(
                TEST_SETTINGS,
                alert_dependencies=make_alert_dependencies(queue),
            ),
            "POST",
            "/api/v1/alerts",
            json_body={
                "source": "monitor",
                "payload": {"title": "CPU", "severity": "critical"},
            },
        )

        response_request_id = response.headers["x-request-id"]
        self.assertEqual(queue.enqueued[0].request_id, response_request_id)
        self.assertEqual(UUID(response_request_id).version, 4)

    async def test_configured_prefix_registers_v1_alert_route(self):
        settings = AppSettings.model_validate(
            {**TEST_SETTINGS.model_dump(), "api": {"route_prefix": "/hooks"}}
        )
        response = await asgi_request(
            create_app(
                settings,
                alert_dependencies=make_alert_dependencies(FakeQueue()),
            ),
            "POST",
            "/hooks/v1/alerts",
            json_body={
                "source": "monitor",
                "payload": {"title": "CPU", "severity": "critical"},
            },
        )

        self.assertEqual(response.json()["code"], 100000)

    async def test_default_dependencies_leave_health_available(self):
        response = await asgi_request(create_app(TEST_SETTINGS), "GET", "/health")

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

    async def test_missing_queue_fails_explicitly(self):
        response = await asgi_request(
            create_app(TEST_SETTINGS),
            "POST",
            "/api/v1/alerts",
            json_body={"source": "monitor", "payload": {}},
        )

        self.assert_error_response(response, 114001)

    async def test_unknown_source_uses_registry_error(self):
        response = await asgi_request(
            create_app(
                TEST_SETTINGS,
                alert_dependencies=AlertDependencies(
                    adapters=WebhookAdapterRegistry(),
                    normalizer=AlertNormalizer(IdGenerator()),
                    queue=FakeQueue(),
                ),
            ),
            "POST",
            "/api/v1/alerts",
            json_body={"source": "missing", "payload": {}},
        )

        self.assert_error_response(response, 116001)
        self.assertEqual(response.json()["data"], {"source": "missing"})

    async def test_invalid_request_uses_validation_error(self):
        response = await asgi_request(
            create_app(
                TEST_SETTINGS,
                alert_dependencies=make_alert_dependencies(FakeQueue()),
            ),
            "POST",
            "/api/v1/alerts",
            json_body={"source": "monitor"},
        )

        self.assert_error_response(response, 100001)

    async def test_validation_error_excludes_input_and_sensitive_payload(self):
        sensitive_marker = "validation-secret-8f307bf8"
        response = await asgi_request(
            create_app(
                TEST_SETTINGS,
                alert_dependencies=make_alert_dependencies(FakeQueue()),
            ),
            "POST",
            "/api/v1/alerts",
            json_body={"source": "monitor", "payload": sensitive_marker},
        )

        payload = response.json()
        self.assert_error_response(response, 100001)
        self.assertEqual(
            payload["data"],
            [
                {
                    "type": "dict_type",
                    "loc": ["body", "payload"],
                    "msg": "Input should be a valid dictionary",
                }
            ],
        )
        self.assertNotIn(sensitive_marker, str(payload))

        def assert_no_input(value: object) -> None:
            if isinstance(value, dict):
                self.assertNotIn("input", value)
                for item in value.values():
                    assert_no_input(item)
            elif isinstance(value, list):
                for item in value:
                    assert_no_input(item)

        assert_no_input(payload)

    async def test_invalid_adapter_output_is_not_enqueued(self):
        queue = FakeQueue()
        response = await asgi_request(
            create_app(
                TEST_SETTINGS,
                alert_dependencies=make_alert_dependencies(queue, InvalidAdapter()),
            ),
            "POST",
            "/api/v1/alerts",
            json_body={"source": "monitor", "payload": {}},
            raise_app_exceptions=False,
        )

        self.assert_error_response(response, 100999)
        self.assertEqual(queue.enqueued, [])

    async def test_enqueue_failure_returns_stable_alert_error_without_receipt(self):
        private_error = "queue unavailable: private backend details"
        queue = FakeQueue(RuntimeError(private_error))
        response = await asgi_request(
            create_app(
                TEST_SETTINGS,
                alert_dependencies=make_alert_dependencies(queue),
            ),
            "POST",
            "/api/v1/alerts",
            json_body={
                "source": "monitor",
                "payload": {"title": "CPU", "severity": "critical"},
            },
            raise_app_exceptions=False,
        )

        payload = response.json()
        self.assert_error_response(response, 114002)
        self.assertEqual(payload["message"], "alert enqueue failed")
        self.assertIsNone(payload["data"])
        self.assertNotIn(private_error, str(payload))
        self.assertEqual(queue.enqueued, [])

    async def test_v2_alert_route_is_absent(self):
        response = await asgi_request(
            create_app(
                TEST_SETTINGS,
                alert_dependencies=make_alert_dependencies(FakeQueue()),
            ),
            "POST",
            "/api/v2/alerts",
            json_body={"source": "monitor", "payload": {}},
        )

        self.assert_error_response(response, 100002)

    def test_alert_dependencies_are_frozen(self):
        dependencies = make_alert_dependencies(FakeQueue())

        with self.assertRaises(FrozenInstanceError):
            dependencies.queue = None


if __name__ == "__main__":
    unittest.main()
