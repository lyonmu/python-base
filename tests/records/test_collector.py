import inspect
import json
import logging
import unittest
from datetime import UTC, datetime

from python_base.agents.models import AgentEvent, AgentResult
from python_base.common.ids import IdGenerator
from python_base.records.collector import ConversationCollector
from python_base.records.models import AnalysisRecord
from python_base.records.sink import RecordSink


class FixedIdGenerator(IdGenerator):
    def new(self) -> str:
        return "record-1"


def make_result(task_id: str = "task-1") -> AgentResult:
    return AgentResult(
        task_id=task_id,
        agent_name="analyzer",
        parent_agent_id="coordinator",
        status="success",
        content={"verdict": "escalate"},
    )


class ConversationCollectorTest(unittest.IsolatedAsyncioTestCase):
    async def test_preserves_every_raw_event_and_sorts_only_when_building(self):
        collector = ConversationCollector(FixedIdGenerator())
        raw_content = {"token": "raw-secret", "nested": ["unchanged"]}
        later = AgentEvent(
            sequence=1,
            kind="tool",
            role="tool",
            agent_id="analyzer",
            content=raw_content,
        )
        earlier = AgentEvent(
            sequence=0,
            kind="user",
            role="user",
            agent_id="analyzer",
            content="analyze raw-secret",
        )

        await collector.on_event(later)
        await collector.on_event(earlier)
        record = collector.build("alert-1", make_result())

        self.assertEqual([entry.sequence for entry in record.conversation], [0, 1])
        self.assertEqual(record.conversation[0].content, "analyze raw-secret")
        self.assertEqual(record.conversation[1].content, raw_content)
        self.assertEqual(record.conversation[1].created_at, later.created_at)

    async def test_duplicate_sequence_fails_explicitly_when_building(self):
        collector = ConversationCollector(FixedIdGenerator())
        for content in ("first", "second"):
            await collector.on_event(
                AgentEvent(
                    sequence=2,
                    kind="assistant",
                    role="assistant",
                    agent_id="analyzer",
                    content=content,
                )
            )

        with self.assertRaisesRegex(ValueError, "duplicate event sequence: 2"):
            collector.build("alert-1", make_result())

    async def test_build_uses_result_fields_utc_times_and_is_json_serializable(self):
        before_start = datetime.now(UTC)
        collector = ConversationCollector(FixedIdGenerator())
        after_start = datetime.now(UTC)
        event_time = datetime(2026, 8, 12, 9, 30, tzinfo=UTC)
        await collector.on_event(
            AgentEvent(
                sequence=0,
                kind="assistant",
                role="assistant",
                agent_id="analyzer",
                content={"values": (1, 2)},
                created_at=event_time,
            )
        )
        before_complete = datetime.now(UTC)

        record = collector.build("alert-1", make_result("task-result"))
        after_complete = datetime.now(UTC)

        self.assertEqual(record.record_id, "record-1")
        self.assertEqual(record.alert_id, "alert-1")
        self.assertEqual(record.task_id, "task-result")
        self.assertEqual(record.agent_name, "analyzer")
        self.assertEqual(record.parent_agent_id, "coordinator")
        self.assertEqual(record.status, "success")
        self.assertEqual(record.final_result, {"verdict": "escalate"})
        self.assertLessEqual(before_start, record.started_at)
        self.assertLessEqual(record.started_at, after_start)
        self.assertLessEqual(before_complete, record.completed_at)
        self.assertLessEqual(record.completed_at, after_complete)
        self.assertIs(record.started_at.tzinfo, UTC)
        self.assertIs(record.completed_at.tzinfo, UTC)
        self.assertEqual(record.conversation[0].created_at, event_time)
        self.assertIsInstance(json.loads(record.model_dump_json()), dict)

    async def test_collecting_and_building_emit_no_logs_and_require_no_sink(self):
        captured: list[logging.LogRecord] = []

        class CaptureHandler(logging.Handler):
            def emit(self, record: logging.LogRecord) -> None:
                captured.append(record)

        handler = CaptureHandler()
        root = logging.getLogger()
        root.addHandler(handler)
        try:
            collector = ConversationCollector(FixedIdGenerator())
            await collector.on_event(
                AgentEvent(
                    sequence=0,
                    kind="tool",
                    role="tool",
                    agent_id="analyzer",
                    content={"password": "must-remain-raw"},
                )
            )
            record = collector.build("alert-1", make_result())
        finally:
            root.removeHandler(handler)

        self.assertEqual(captured, [])
        self.assertEqual(record.conversation[0].content["password"], "must-remain-raw")


class RecordSinkTest(unittest.TestCase):
    def test_is_runtime_checkable_async_submit_protocol(self):
        class MemorySink:
            def __init__(self) -> None:
                self.records: list[AnalysisRecord] = []

            async def submit(self, record: AnalysisRecord) -> None:
                self.records.append(record)

        signature = inspect.signature(RecordSink.submit)

        self.assertIsInstance(MemorySink(), RecordSink)
        self.assertTrue(inspect.iscoroutinefunction(RecordSink.submit))
        self.assertEqual(list(signature.parameters), ["self", "record"])
        self.assertEqual(signature.return_annotation, None)


if __name__ == "__main__":
    unittest.main()
