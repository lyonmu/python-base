from typing import Protocol, runtime_checkable

from python_base.records.models import AnalysisRecord


@runtime_checkable
class RecordSink(Protocol):
    """提交分析记录的异步边界，不约束具体存储实现。"""

    async def submit(self, record: AnalysisRecord) -> None: ...
