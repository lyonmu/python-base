import inspect
import unittest

from python_base.alerts.convergence import AlertConverger, PassThroughConverger
from python_base.alerts.models import Alert
from python_base.alerts.queue import AlertQueue


def make_alert(alert_id: str) -> Alert:
    return Alert(
        alert_id=alert_id,
        source="monitor",
        title="CPU high",
        severity="critical",
        raw_payload={"cpu": 99},
    )


class FakeAlertQueue:
    async def enqueue(self, alert: Alert) -> None:
        pass

    async def get(self) -> Alert:
        return make_alert("queued-alert")

    async def acknowledge(self, alert_id: str) -> None:
        pass

    async def reject(self, alert_id: str, reason: str) -> None:
        pass


class AlertQueueProtocolTest(unittest.TestCase):
    def test_fake_queue_satisfies_runtime_protocol(self):
        self.assertIsInstance(FakeAlertQueue(), AlertQueue)

    def test_defines_exact_async_method_signatures(self):
        expected_signatures = {
            "enqueue": "(self, alert: python_base.alerts.models.Alert) -> None",
            "get": "(self) -> python_base.alerts.models.Alert",
            "acknowledge": "(self, alert_id: str) -> None",
            "reject": "(self, alert_id: str, reason: str) -> None",
        }

        for method_name, expected_signature in expected_signatures.items():
            with self.subTest(method=method_name):
                method = getattr(AlertQueue, method_name)
                self.assertTrue(inspect.iscoroutinefunction(method))
                self.assertEqual(str(inspect.signature(method)), expected_signature)


class AlertConvergerProtocolTest(unittest.TestCase):
    def test_pass_through_converger_satisfies_runtime_protocol(self):
        self.assertIsInstance(PassThroughConverger(), AlertConverger)

    def test_defines_exact_async_method_signature(self):
        method = AlertConverger.converge

        self.assertTrue(inspect.iscoroutinefunction(method))
        self.assertEqual(
            str(inspect.signature(method)),
            "(self, alert: python_base.alerts.models.Alert) -> tuple[python_base.alerts.models.Alert, ...]",
        )


class PassThroughConvergerTest(unittest.IsolatedAsyncioTestCase):
    async def test_returns_the_same_alert_once(self):
        alert = make_alert("a-1")

        result = await PassThroughConverger().converge(alert)

        self.assertEqual(result, (alert,))
        self.assertIs(result[0], alert)


if __name__ == "__main__":
    unittest.main()
