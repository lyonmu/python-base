import asyncio

from python_base.agents.orchestrator import AgentOrchestrator
from python_base.alerts.convergence import AlertConverger
from python_base.alerts.models import Alert, AlertAnalysis, AlertProcessingResult
from python_base.channels.dispatcher import ChannelDispatcher
from python_base.channels.models import ChannelMessage
from python_base.channels.routing import ChannelRouter
from python_base.common.ids import IdGenerator
from python_base.common.logging import log
from python_base.records.collector import ConversationCollector
from python_base.records.models import AnalysisRecord
from python_base.records.sink import RecordSink


class AlertPipeline:
    """收敛 Alert，并依次分析后并发执行独立后处理分支。"""

    def __init__(
        self,
        converger: AlertConverger,
        orchestrator: AgentOrchestrator,
        agent_name: str,
        router: ChannelRouter,
        dispatcher: ChannelDispatcher,
        ids: IdGenerator,
        record_sink: RecordSink | None = None,
    ) -> None:
        self._converger = converger
        self._orchestrator = orchestrator
        self._agent_name = agent_name
        self._router = router
        self._dispatcher = dispatcher
        self._ids = ids
        self._record_sink = record_sink

    async def process(self, alert: Alert) -> AlertProcessingResult:
        """收敛并逐个分析 Alert，保持收敛结果顺序。"""
        converged = await self._converger.converge(alert)
        analyses = tuple([await self._analyze(item) for item in converged])
        return AlertProcessingResult(analyses=analyses)

    async def _analyze(self, alert: Alert) -> AlertAnalysis:
        collector = ConversationCollector(self._ids)
        result = await self._orchestrator.dispatch(
            self._agent_name,
            goal="Analyze the alert",
            context={"alert": alert.model_dump(mode="json")},
            request_id=alert.request_id,
            event_handler=collector.on_event,
        )
        record = collector.build(alert.alert_id, result)
        message = ChannelMessage(alert_id=alert.alert_id, analysis=result.content)

        # 路由失败时两个后处理分支均未启动，由调用方按处理异常处置。
        channel_names = await self._router.route(alert, result)
        deliveries_task = asyncio.create_task(
            self._dispatcher.dispatch(channel_names, message)
        )
        record_task = asyncio.create_task(self._submit_record(record))
        deliveries, _ = await asyncio.gather(deliveries_task, record_task)
        return AlertAnalysis(
            alert=alert,
            agent_result=result,
            deliveries=deliveries,
        )

    async def _submit_record(self, record: AnalysisRecord) -> None:
        if self._record_sink is None:
            return
        try:
            await self._record_sink.submit(record)
        except Exception:
            # 仅记录定位所需标识，禁止输出 Record、Alert 或异常文本。
            log.error(
                "record_submission_failed",
                record_id=record.record_id,
                alert_id=record.alert_id,
            )
