import unittest

from python_base.alerts.models import Alert, AlertProcessingResult
from python_base.alerts.worker import AlertWorker


def make_alert() -> Alert:
    return Alert(
        alert_id="alert-1",
        source="monitor",
        title="private title",
        severity="critical",
        raw_payload={"secret": "raw-alert-content"},
    )


class FakeQueue:
    def __init__(self, alert: Alert, calls: list[str]) -> None:
        self.alert = alert
        self.calls = calls
        self.reject_reason: str | None = None

    async def get(self) -> Alert:
        self.calls.append("get")
        return self.alert

    async def acknowledge(self, alert_id: str) -> None:
        self.calls.append(f"ack:{alert_id}")

    async def reject(self, alert_id: str, reason: str) -> None:
        self.calls.append(f"reject:{alert_id}")
        self.reject_reason = reason


class FakePipeline:
    def __init__(
        self,
        calls: list[str],
        result: AlertProcessingResult | None = None,
        error: Exception | None = None,
    ) -> None:
        self.calls = calls
        self.result = result
        self.error = error

    async def process(self, alert: Alert) -> AlertProcessingResult:
        self.calls.append(f"process:{alert.alert_id}")
        if self.error is not None:
            raise self.error
        assert self.result is not None
        return self.result


class AlertWorkerTest(unittest.IsolatedAsyncioTestCase):
    async def test_acknowledges_only_after_successful_processing(self):
        calls: list[str] = []
        expected = AlertProcessingResult(analyses=())
        worker = AlertWorker(
            queue=FakeQueue(make_alert(), calls),
            pipeline=FakePipeline(calls, result=expected),
        )

        result = await worker.run_once()

        self.assertIs(result, expected)
        self.assertEqual(calls, ["get", "process:alert-1", "ack:alert-1"])

    async def test_processing_failure_rejects_with_safe_type_and_reraises(self):
        calls: list[str] = []
        queue = FakeQueue(make_alert(), calls)
        error = RuntimeError("raw-alert-content private title critical")
        worker = AlertWorker(
            queue=queue,
            pipeline=FakePipeline(calls, error=error),
        )

        with self.assertRaises(RuntimeError) as raised:
            await worker.run_once()

        self.assertIs(raised.exception, error)
        self.assertEqual(calls, ["get", "process:alert-1", "reject:alert-1"])
        self.assertEqual(queue.reject_reason, "RuntimeError")
        self.assertNotIn("raw-alert-content", queue.reject_reason)
        self.assertNotIn("private title", queue.reject_reason)


if __name__ == "__main__":
    unittest.main()
