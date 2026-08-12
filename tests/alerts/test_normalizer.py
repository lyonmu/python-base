import unittest
from datetime import UTC, datetime, timedelta, timezone
from uuid import UUID

from pydantic import ValidationError

from python_base.alerts.models import Alert
from python_base.alerts.normalizer import AlertNormalizer
from python_base.common.ids import IdGenerator
from python_base.webhooks.models import AlertDraft


def make_alert(**changes: object) -> Alert:
    values = {
        "alert_id": "alert-1",
        "source": "monitor",
        "title": "CPU high",
        "severity": "critical",
        "raw_payload": {"cpu": 99},
    }
    values.update(changes)
    return Alert(**values)


class AlertModelTest(unittest.TestCase):
    def test_alert_is_frozen_and_defaults_received_at_to_utc(self):
        alert = make_alert()

        self.assertIs(alert.received_at.tzinfo, UTC)
        with self.assertRaises(ValidationError):
            alert.title = "changed"

    def test_alert_rejects_naive_received_at(self):
        with self.assertRaises(ValidationError):
            make_alert(received_at=datetime(2026, 8, 11, 12, 0))

    def test_alert_converts_aware_received_at_to_utc(self):
        received_at = datetime(
            2026,
            8,
            11,
            20,
            0,
            tzinfo=timezone(timedelta(hours=8)),
        )

        alert = make_alert(received_at=received_at)

        self.assertEqual(alert.received_at, datetime(2026, 8, 11, 12, 0, tzinfo=UTC))
        self.assertIs(alert.received_at.tzinfo, UTC)


class AlertNormalizerTest(unittest.TestCase):
    def test_normalize_generates_alert_id_and_preserves_raw_payload(self):
        draft = AlertDraft(
            source="monitor",
            title="CPU high",
            severity="critical",
            payload={"cpu": 99},
        )

        alert = AlertNormalizer(IdGenerator()).normalize(draft, request_id="request-1")

        UUID(alert.alert_id)
        self.assertEqual(alert.request_id, "request-1")
        self.assertEqual(alert.source, "monitor")
        self.assertEqual(alert.title, "CPU high")
        self.assertEqual(alert.severity, "critical")
        self.assertEqual(alert.raw_payload, {"cpu": 99})
        self.assertIs(alert.received_at.tzinfo, UTC)

    def test_normalize_rejects_non_alert_draft_input(self):
        with self.assertRaises(TypeError):
            AlertNormalizer(IdGenerator()).normalize({"source": "monitor"})  # type: ignore[arg-type]


if __name__ == "__main__":
    unittest.main()
