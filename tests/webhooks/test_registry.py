import inspect
import unittest

from pydantic import ValidationError

from python_base.common.codes import ResponseCode
from python_base.common.exceptions import AppException
from python_base.webhooks.adapters import WebhookAdapter
from python_base.webhooks.models import AlertDraft, WebhookEnvelope
from python_base.webhooks.registry import WebhookAdapterRegistry


class DraftAdapter:
    def decode(self, envelope: WebhookEnvelope) -> AlertDraft:
        return AlertDraft(
            source=envelope.source,
            title="CPU high",
            severity="critical",
            payload=envelope.payload,
        )


class InvalidAdapter:
    def decode(self, envelope: WebhookEnvelope) -> AlertDraft:
        return {"source": envelope.source}  # type: ignore[return-value]


class WebhookContractTest(unittest.TestCase):
    def test_models_are_frozen_and_payload_defaults_are_independent(self):
        first = WebhookEnvelope(source="monitor", payload={"cpu": 99})
        second = WebhookEnvelope(source="monitor", payload={})
        draft = AlertDraft(
            source="monitor",
            title="CPU high",
            severity="critical",
            payload=first.payload,
        )

        with self.assertRaises(ValidationError):
            first.source = "other"
        with self.assertRaises(ValidationError):
            draft.title = "changed"
        first.headers["trace"] = "one"
        self.assertEqual(second.headers, {})

    def test_adapter_protocol_is_runtime_checkable(self):
        parameters = inspect.signature(WebhookAdapter.decode).parameters

        self.assertIsInstance(DraftAdapter(), WebhookAdapter)
        self.assertEqual(tuple(parameters), ("self", "envelope"))
        self.assertIs(parameters["envelope"].annotation, WebhookEnvelope)
        self.assertIs(inspect.signature(WebhookAdapter.decode).return_annotation, AlertDraft)


class WebhookAdapterRegistryTest(unittest.TestCase):
    def test_register_and_get_adapter_by_unique_source(self):
        registry = WebhookAdapterRegistry()
        adapter = DraftAdapter()
        registry.register("monitor", adapter)
        envelope = WebhookEnvelope(source="monitor", payload={"cpu": 99})

        draft = registry.get("monitor").decode(envelope)

        self.assertEqual(draft.source, "monitor")
        self.assertEqual(draft.payload, {"cpu": 99})

    def test_duplicate_source_fails_with_explicit_code(self):
        registry = WebhookAdapterRegistry()
        registry.register("monitor", DraftAdapter())

        with self.assertRaises(AppException) as context:
            registry.register("monitor", DraftAdapter())

        self.assertIs(
            context.exception.response_code,
            ResponseCode.WEBHOOK_SOURCE_ALREADY_REGISTERED,
        )
        self.assertEqual(context.exception.response_code.code, 116002)

    def test_missing_source_fails_with_explicit_code_and_source(self):
        registry = WebhookAdapterRegistry()

        with self.assertRaises(AppException) as context:
            registry.get("missing")

        self.assertIs(
            context.exception.response_code,
            ResponseCode.WEBHOOK_SOURCE_NOT_FOUND,
        )
        self.assertEqual(context.exception.response_code.code, 116001)
        self.assertEqual(context.exception.data, {"source": "missing"})

    def test_get_adapter_rejects_non_alert_draft_output(self):
        registry = WebhookAdapterRegistry()
        registry.register("monitor", InvalidAdapter())
        envelope = WebhookEnvelope(source="monitor", payload={})

        with self.assertRaises(TypeError):
            registry.get("monitor").decode(envelope)


if __name__ == "__main__":
    unittest.main()
