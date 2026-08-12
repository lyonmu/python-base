import asyncio
import unittest
from unittest.mock import patch

from pydantic import ValidationError

from python_base.agents.models import AgentEvent, AgentResult
from python_base.alerts.models import Alert, AlertAnalysis, AlertProcessingResult
from python_base.alerts.pipeline import AlertPipeline
from python_base.channels.dispatcher import ChannelDispatcher
from python_base.channels.models import ChannelMessage, ChannelSpec, DeliveryResult
from python_base.channels.registry import ChannelRegistry
from python_base.common.ids import IdGenerator


class FixedIds(IdGenerator):
    def __init__(self) -> None:
        self._next = 0

    def new(self) -> str:
        self._next += 1
        return f"record-{self._next}"


def make_alert(alert_id: str = "alert-1") -> Alert:
    return Alert(
        alert_id=alert_id,
        request_id="request-1",
        source="monitor",
        title="CPU high",
        severity="critical",
        raw_payload={"secret": "raw-alert"},
    )


class FakeConverger:
    def __init__(self, alerts: tuple[Alert, ...], calls: list[str]) -> None:
        self.alerts = alerts
        self.calls = calls

    async def converge(self, alert: Alert) -> tuple[Alert, ...]:
        self.calls.append(f"converge:{alert.alert_id}")
        return self.alerts


class FakeOrchestrator:
    def __init__(self, calls: list[str]) -> None:
        self.calls = calls
        self.contexts: list[dict[str, object]] = []

    async def dispatch(
        self,
        agent_name: str,
        goal: str,
        context: dict[str, object],
        request_id: str | None = None,
        parent_agent_id: str | None = None,
        event_handler=None,
    ) -> AgentResult:
        alert_data = context["alert"]
        assert isinstance(alert_data, dict)
        alert_id = str(alert_data["alert_id"])
        self.calls.append(f"agent:{alert_id}")
        self.contexts.append(context)
        await event_handler(
            AgentEvent(
                sequence=0,
                kind="tool",
                role="tool",
                agent_id=agent_name,
                content={"secret": f"raw-event-{alert_id}"},
            )
        )
        return AgentResult(
            task_id=f"task-{alert_id}",
            agent_name=agent_name,
            status="success",
            content={"analysis": alert_id},
        )


class FakeRouter:
    def __init__(self, calls: list[str], error: Exception | None = None) -> None:
        self.calls = calls
        self.error = error

    async def route(
        self, alert: Alert, result: AgentResult
    ) -> tuple[str, ...]:
        self.calls.append(f"route:{alert.alert_id}")
        if self.error is not None:
            raise self.error
        return ("ops",)


class RecordingSink:
    def __init__(
        self,
        calls: list[str],
        started: asyncio.Event | None = None,
        release: asyncio.Event | None = None,
        error: BaseException | None = None,
        completed: asyncio.Event | None = None,
    ) -> None:
        self.calls = calls
        self.started = started
        self.release = release
        self.error = error
        self.completed = completed
        self.records = []

    async def submit(self, record) -> None:
        self.calls.append(f"record:{record.alert_id}")
        self.records.append(record)
        if self.started is not None:
            self.started.set()
        if self.release is not None:
            await self.release.wait()
        if self.error is not None:
            raise self.error
        if self.completed is not None:
            self.completed.set()


class RecordingDispatcher:
    def __init__(
        self,
        calls: list[str],
        started: asyncio.Event | None = None,
        release: asyncio.Event | None = None,
        error: Exception | None = None,
    ) -> None:
        self.calls = calls
        self.started = started
        self.release = release
        self.error = error

    async def dispatch(
        self, names: tuple[str, ...], message: ChannelMessage
    ) -> tuple[DeliveryResult, ...]:
        self.calls.append(f"channel:{message.alert_id}")
        if self.started is not None:
            self.started.set()
        if self.release is not None:
            await self.release.wait()
        if self.error is not None:
            raise self.error
        return (DeliveryResult(channel_name=names[0], success=True),)


class RaisingSender:
    async def send(self, message: ChannelMessage) -> DeliveryResult:
        raise RuntimeError("private channel failure")


class AlertPipelineTest(unittest.IsolatedAsyncioTestCase):
    def make_pipeline(
        self,
        alerts: tuple[Alert, ...],
        calls: list[str],
        *,
        router=None,
        dispatcher=None,
        sink=None,
    ) -> AlertPipeline:
        return AlertPipeline(
            converger=FakeConverger(alerts, calls),
            orchestrator=FakeOrchestrator(calls),
            agent_name="analyzer",
            router=router or FakeRouter(calls),
            dispatcher=dispatcher or RecordingDispatcher(calls),
            ids=FixedIds(),
            record_sink=sink,
        )

    async def test_processes_each_converged_alert_once_in_complete_order(self):
        calls: list[str] = []
        first = make_alert("alert-a")
        second = make_alert("alert-b")
        sink = RecordingSink(calls)
        pipeline = self.make_pipeline((first, second), calls, sink=sink)

        result = await pipeline.process(make_alert("incoming"))

        self.assertEqual(
            calls,
            [
                "converge:incoming",
                "agent:alert-a",
                "route:alert-a",
                "channel:alert-a",
                "record:alert-a",
                "agent:alert-b",
                "route:alert-b",
                "channel:alert-b",
                "record:alert-b",
            ],
        )
        self.assertEqual([item.alert for item in result.analyses], [first, second])
        self.assertEqual(len(result.analyses), 2)
        self.assertEqual(
            sink.records[0].conversation[0].content,
            {"secret": "raw-event-alert-a"},
        )

    async def test_channel_dispatch_and_record_submission_start_concurrently(self):
        calls: list[str] = []
        channel_started = asyncio.Event()
        record_started = asyncio.Event()
        release = asyncio.Event()
        pipeline = self.make_pipeline(
            (make_alert(),),
            calls,
            dispatcher=RecordingDispatcher(calls, channel_started, release),
            sink=RecordingSink(calls, record_started, release),
        )

        processing = asyncio.create_task(pipeline.process(make_alert("incoming")))
        await asyncio.wait_for(channel_started.wait(), timeout=1)
        await asyncio.wait_for(record_started.wait(), timeout=1)
        self.assertFalse(processing.done())
        release.set()
        await processing

    async def test_record_failure_logs_safe_metadata_without_changing_analysis(self):
        calls: list[str] = []
        alert = make_alert()
        sink = RecordingSink(
            calls,
            error=RuntimeError("raw-event-alert-1 must not be logged"),
        )
        pipeline = self.make_pipeline((alert,), calls, sink=sink)

        with patch("python_base.alerts.pipeline.log") as pipeline_log:
            result = await pipeline.process(alert)

        self.assertEqual(result.analyses[0].agent_result.content, {"analysis": "alert-1"})
        self.assertEqual(result.analyses[0].deliveries[0].success, True)
        pipeline_log.error.assert_called_once_with(
            "record_submission_failed",
            record_id="record-1",
            alert_id="alert-1",
        )
        logged = str(pipeline_log.error.call_args)
        self.assertNotIn("raw-event-alert-1", logged)
        self.assertNotIn("CPU high", logged)
        self.assertNotIn("critical", logged)

    async def test_single_channel_failure_is_isolated_and_record_is_submitted(self):
        calls: list[str] = []
        registry = ChannelRegistry()
        registry.register(ChannelSpec(name="ops", sender=RaisingSender()))
        sink = RecordingSink(calls)
        pipeline = self.make_pipeline(
            (make_alert(),),
            calls,
            dispatcher=ChannelDispatcher(registry),
            sink=sink,
        )

        result = await pipeline.process(make_alert())

        self.assertEqual(len(sink.records), 1)
        self.assertEqual(
            result.analyses[0].deliveries,
            (DeliveryResult(channel_name="ops", success=False, error="delivery failed"),),
        )

    async def test_route_failure_submits_record_before_propagating(self):
        calls: list[str] = []
        sink = RecordingSink(calls)
        error = RuntimeError("route failed")
        pipeline = self.make_pipeline(
            (make_alert(),),
            calls,
            router=FakeRouter(calls, error),
            sink=sink,
        )

        with self.assertRaises(RuntimeError) as raised:
            await pipeline.process(make_alert())

        self.assertIs(raised.exception, error)
        self.assertEqual(len(sink.records), 1)
        self.assertIn("record:alert-1", calls)

    async def test_dispatcher_failure_waits_for_record_before_propagating(self):
        calls: list[str] = []
        record_started = asyncio.Event()
        release_record = asyncio.Event()
        record_completed = asyncio.Event()
        error = RuntimeError("dispatcher failed")
        pipeline = self.make_pipeline(
            (make_alert(),),
            calls,
            dispatcher=RecordingDispatcher(calls, error=error),
            sink=RecordingSink(
                calls,
                started=record_started,
                release=release_record,
                completed=record_completed,
            ),
        )

        processing = asyncio.create_task(pipeline.process(make_alert()))
        await asyncio.wait_for(record_started.wait(), timeout=1)
        await asyncio.sleep(0)
        self.assertFalse(processing.done())
        release_record.set()

        with self.assertRaises(RuntimeError) as raised:
            await processing

        self.assertIs(raised.exception, error)
        self.assertTrue(record_completed.is_set())

    async def test_record_cancellation_is_propagated(self):
        calls: list[str] = []
        pipeline = self.make_pipeline(
            (make_alert(),),
            calls,
            sink=RecordingSink(calls, error=asyncio.CancelledError()),
        )

        with self.assertRaises(asyncio.CancelledError):
            await pipeline.process(make_alert())

    async def test_record_cancellation_takes_priority_over_channel_failure(self):
        calls: list[str] = []
        channel_error = RuntimeError("dispatcher failed")
        pipeline = self.make_pipeline(
            (make_alert(),),
            calls,
            dispatcher=RecordingDispatcher(calls, error=channel_error),
            sink=RecordingSink(calls, error=asyncio.CancelledError()),
        )

        with self.assertRaises(asyncio.CancelledError):
            await pipeline.process(make_alert())

    async def test_no_sink_returns_without_logging_or_fake_persistence(self):
        calls: list[str] = []
        pipeline = self.make_pipeline((make_alert(),), calls)

        with patch("python_base.alerts.pipeline.log") as pipeline_log:
            result = await pipeline.process(make_alert())

        self.assertEqual(len(result.analyses), 1)
        pipeline_log.assert_not_called()


class AlertResultModelTest(unittest.TestCase):
    def test_result_models_are_frozen(self):
        alert = make_alert()
        agent_result = AgentResult(
            task_id="task-1",
            agent_name="analyzer",
            status="success",
        )
        analysis = AlertAnalysis(
            alert=alert,
            agent_result=agent_result,
            deliveries=(),
        )
        result = AlertProcessingResult(analyses=(analysis,))

        with self.assertRaises(ValidationError):
            analysis.deliveries = ()
        with self.assertRaises(ValidationError):
            result.analyses = ()


if __name__ == "__main__":
    unittest.main()
