from datetime import UTC, datetime

from python_base.agents.models import AgentEvent, AgentResult
from python_base.common.ids import IdGenerator
from python_base.records.models import AnalysisRecord, ConversationEntry


class ConversationCollector:
    """在内存中原样收集事件，并构建完整分析记录。"""

    def __init__(self, id_generator: IdGenerator) -> None:
        self._id_generator = id_generator
        self._started_at = datetime.now(UTC)
        self._entries: list[ConversationEntry] = []

    async def on_event(self, event: AgentEvent) -> None:
        """逐个保留事件内容，不脱敏、不输出日志、不执行持久化。"""
        self._entries.append(
            ConversationEntry(
                sequence=event.sequence,
                kind=event.kind,
                role=event.role,
                content=event.content,
                created_at=event.created_at,
            )
        )

    def build(self, alert_id: str, result: AgentResult) -> AnalysisRecord:
        """校验 sequence 唯一性后，按 sequence 构建不可变记录。"""
        sequences: set[int] = set()
        for entry in self._entries:
            if entry.sequence in sequences:
                raise ValueError(f"duplicate event sequence: {entry.sequence}")
            sequences.add(entry.sequence)

        return AnalysisRecord(
            record_id=self._id_generator.new(),
            alert_id=alert_id,
            task_id=result.task_id,
            agent_name=result.agent_name,
            parent_agent_id=result.parent_agent_id,
            status=result.status,
            final_result=result.content,
            started_at=self._started_at,
            completed_at=datetime.now(UTC),
            conversation=tuple(sorted(self._entries, key=lambda entry: entry.sequence)),
        )
