# Alert Processing, Channel, and Record Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Add a testable Alert flow from `POST /api/v1/alerts` through queue and convergence boundaries to Agent analysis, independent Channel delivery, and complete raw conversation Record submission.

**Architecture:** A source adapter plus normalizer converts inbound payloads to canonical immutable Alerts before `AlertQueue.enqueue`. A worker runs a replaceable converger and pre-registered analysis Agent; Channel and Record are separate post-analysis branches. Queue, concrete convergence, concrete Channel senders, and Record storage remain protocols so infrastructure choices can be added later without changing API or Agent contracts.

**Tech Stack:** Python 3.12, FastAPI, Pydantic 2, asyncio, existing Agent orchestration contracts, unittest.

## Global Constraints

- Complete the foundation and Agent capability plans first.
- Do not add a concrete queue, convergence store, external Channel, or Record persistence implementation.
- `POST /api/v1/alerts` returns HTTP `200` and business code `100000` only after queue acknowledgment; do not add `data.status`.
- The default `PassThroughConverger` forwards every Alert unchanged.
- Channel selection is owned by `ChannelRouter`, not Webhook or Agent.
- Record contains raw complete conversation content and must never be copied into logs or normal API responses.
- Record submission failure cannot change the Agent result or block Channel delivery.

## File Map

- `src/python_base/webhooks/models.py`, `registry.py`, `adapters.py`: source payload boundary.
- `src/python_base/alerts/models.py`, `normalizer.py`, `queue.py`, `convergence.py`: canonical Alert and replaceable boundaries.
- `src/python_base/records/models.py`, `collector.py`, `sink.py`: raw conversation collection and asynchronous handoff.
- `src/python_base/channels/models.py`, `registry.py`, `routing.py`, `dispatcher.py`: target selection and independent deliveries.
- `src/python_base/alerts/pipeline.py`, `worker.py`: end-to-end asynchronous domain orchestration.
- `src/python_base/service/alert.py`, `api/v1/alerts.py`, `router/v1/alerts.py`: V1 Web chain.
- `src/python_base/main.py`: mounts V1 Alert endpoint with explicit dependencies.

---

### Task 1: Webhook Source Contracts and Canonical Alert Normalization

**Files:**
- Create: `src/python_base/webhooks/__init__.py`
- Create: `src/python_base/webhooks/models.py`
- Create: `src/python_base/webhooks/adapters.py`
- Create: `src/python_base/webhooks/registry.py`
- Create: `src/python_base/alerts/__init__.py`
- Create: `src/python_base/alerts/models.py`
- Create: `src/python_base/alerts/normalizer.py`
- Create: `tests/webhooks/test_registry.py`
- Create: `tests/alerts/test_normalizer.py`

**Interfaces:**
- Produces: `WebhookEnvelope(source, payload, headers, request_id=None)` and `AlertDraft`.
- Produces: `WebhookAdapter.decode(envelope) -> AlertDraft` protocol.
- Produces: `WebhookAdapterRegistry.register/get`.
- Produces: `AlertNormalizer.normalize(draft, request_id=None) -> Alert`.

- [ ] **Step 1: Write failing source and normalization tests**

```python
class AlertNormalizerTest(unittest.TestCase):
    def test_normalize_generates_alert_id_and_preserves_raw_payload(self):
        draft = AlertDraft(source="monitor", title="CPU high", severity="critical", payload={"cpu": 99})
        alert = AlertNormalizer(IdGenerator()).normalize(draft, request_id="request-1")
        UUID(alert.alert_id)
        self.assertEqual(alert.source, "monitor")
        self.assertEqual(alert.raw_payload, {"cpu": 99})
```

Add tests for duplicate/missing Webhook adapter codes `116002`/`116001`, immutable Alert models, UTC `received_at`, and adapter output validation.

- [ ] **Step 2: Verify failure**

Run: `poetry run python -m unittest tests.webhooks.test_registry tests.alerts.test_normalizer -v`

Expected: FAIL because Webhook and Alert contracts are missing.

- [ ] **Step 3: Implement source and Alert models**

```python
class WebhookEnvelope(BaseModel):
    model_config = ConfigDict(frozen=True)
    source: str
    payload: dict[str, Any]
    headers: dict[str, str] = Field(default_factory=dict)
    request_id: str | None = None

class AlertDraft(BaseModel):
    model_config = ConfigDict(frozen=True)
    source: str
    title: str
    severity: str
    payload: dict[str, Any]

class Alert(BaseModel):
    model_config = ConfigDict(frozen=True)
    alert_id: str
    request_id: str | None = None
    source: str
    title: str
    severity: str
    raw_payload: dict[str, Any]
    received_at: datetime

class WebhookAdapter(Protocol):
    def decode(self, envelope: WebhookEnvelope) -> AlertDraft: ...
```

Implement `WebhookAdapterRegistry` with explicit duplicate/missing errors and `AlertNormalizer` using `IdGenerator` and UTC timestamps. Do not add a vendor adapter.

- [ ] **Step 4: Run tests and commit**

Run: `poetry run python -m unittest tests.webhooks.test_registry tests.alerts.test_normalizer -v`

Expected: PASS.

```bash
git add src/python_base/webhooks src/python_base/alerts src/python_base/common/codes.py tests/webhooks tests/alerts
git commit -m "feat(alert): 增加 Webhook 与标准 Alert 契约"
```

### Task 2: Alert Queue and Convergence Boundaries

**Files:**
- Create: `src/python_base/alerts/queue.py`
- Create: `src/python_base/alerts/convergence.py`
- Create: `tests/alerts/test_boundaries.py`

**Interfaces:**
- Produces: `AlertQueue.enqueue/get/acknowledge/reject` protocol.
- Produces: `AlertConverger.converge(alert) -> tuple[Alert, ...]` protocol.
- Produces: `PassThroughConverger`.

- [ ] **Step 1: Write failing protocol and pass-through tests**

```python
class PassThroughConvergerTest(unittest.IsolatedAsyncioTestCase):
    async def test_returns_the_same_alert_once(self):
        alert = make_alert("a-1")
        result = await PassThroughConverger().converge(alert)
        self.assertEqual(result, (alert,))
```

Define a fake in the test that satisfies `AlertQueue`; verify runtime protocol checks and the exact async method signatures.

- [ ] **Step 2: Verify failure**

Run: `poetry run python -m unittest tests.alerts.test_boundaries -v`

Expected: FAIL because boundaries are missing.

- [ ] **Step 3: Implement protocols and default converger**

```python
@runtime_checkable
class AlertQueue(Protocol):
    async def enqueue(self, alert: Alert) -> None: ...
    async def get(self) -> Alert: ...
    async def acknowledge(self, alert_id: str) -> None: ...
    async def reject(self, alert_id: str, reason: str) -> None: ...

class PassThroughConverger:
    """在未配置收敛规则时让每条 Alert 原样进入分析。"""
    async def converge(self, alert: Alert) -> tuple[Alert, ...]:
        return (alert,)
```

No in-memory or Redis queue class is permitted in this task.

- [ ] **Step 4: Run tests and commit**

Run: `poetry run python -m unittest tests.alerts.test_boundaries -v`

Expected: PASS.

```bash
git add src/python_base/alerts/queue.py src/python_base/alerts/convergence.py tests/alerts/test_boundaries.py
git commit -m "feat(alert): 定义队列与收敛边界"
```

### Task 3: Complete Conversation Record

**Files:**
- Create: `src/python_base/records/__init__.py`
- Create: `src/python_base/records/models.py`
- Create: `src/python_base/records/collector.py`
- Create: `src/python_base/records/sink.py`
- Create: `tests/records/test_collector.py`

**Interfaces:**
- Produces: `ConversationEntry`, `AnalysisRecord`.
- Produces: `ConversationCollector.on_event(event)`, `build(alert_id, result) -> AnalysisRecord`.
- Produces: `RecordSink.submit(record) -> None` protocol.

- [ ] **Step 1: Write failing raw-order and serialization tests**

```python
class ConversationCollectorTest(unittest.IsolatedAsyncioTestCase):
    async def test_preserves_raw_event_order_and_content(self):
        collector = ConversationCollector(IdGenerator())
        await collector.on_event(AgentEvent(sequence=1, kind="tool", role="tool", agent_id="analyzer", content={"token": "raw"}))
        await collector.on_event(AgentEvent(sequence=0, kind="user", role="user", agent_id="analyzer", content="analyze"))
        record = collector.build("alert-1", make_result("task-1"))
        self.assertEqual([entry.sequence for entry in record.conversation], [0, 1])
        self.assertEqual(record.conversation[1].content, {"token": "raw"})
        json.loads(record.model_dump_json())
```

Also test duplicate sequence rejection, start/end UTC timestamps, task/agent/result fields, and that the collector itself performs no logging or persistence.

- [ ] **Step 2: Verify failure**

Run: `poetry run python -m unittest tests.records.test_collector -v`

Expected: FAIL because Record contracts are missing.

- [ ] **Step 3: Implement Record models, collector, and sink protocol**

```python
class ConversationEntry(BaseModel):
    model_config = ConfigDict(frozen=True)
    sequence: int = Field(ge=0)
    kind: str
    role: str
    content: Any
    created_at: datetime

class AnalysisRecord(BaseModel):
    model_config = ConfigDict(frozen=True)
    record_id: str
    alert_id: str
    task_id: str
    agent_name: str
    parent_agent_id: str | None = None
    status: str
    final_result: Any
    started_at: datetime
    completed_at: datetime
    conversation: tuple[ConversationEntry, ...]
```

`ConversationCollector` records `started_at` during construction, maps every `AgentEvent` without redaction, sorts by sequence only when building, and raises on duplicate sequence. `RecordSink` has only `async submit(record: AnalysisRecord) -> None`.

- [ ] **Step 4: Run tests and commit**

Run: `poetry run python -m unittest tests.records.test_collector -v`

Expected: PASS.

```bash
git add src/python_base/records tests/records
git commit -m "feat(record): 增加完整对话记录边界"
```

### Task 4: Channel Registry, Routing, and Delivery

**Files:**
- Create: `src/python_base/channels/__init__.py`
- Create: `src/python_base/channels/models.py`
- Create: `src/python_base/channels/registry.py`
- Create: `src/python_base/channels/routing.py`
- Create: `src/python_base/channels/dispatcher.py`
- Create: `tests/channels/test_dispatcher.py`

**Interfaces:**
- Produces: `ChannelSpec`, `ChannelMessage`, `DeliveryResult`.
- Produces: `ChannelSender.send(message) -> DeliveryResult` protocol.
- Produces: `ChannelRegistry.register/get`.
- Produces: async `ChannelRouter.route(alert, result) -> tuple[str, ...]` protocol.
- Produces: `ChannelDispatcher.dispatch(names, message) -> tuple[DeliveryResult, ...]`.

- [ ] **Step 1: Write failing independent-delivery tests**

Use two fake senders, one successful and one raising. Verify both are called, output order matches requested channel order, the failed delivery becomes `DeliveryResult(success=False, error="delivery failed")`, and no exception removes the successful result.

- [ ] **Step 2: Verify failure**

Run: `poetry run python -m unittest tests.channels.test_dispatcher -v`

Expected: FAIL because Channel modules are missing.

- [ ] **Step 3: Implement Channel contracts and dispatcher**

```python
class DeliveryResult(BaseModel):
    model_config = ConfigDict(frozen=True)
    channel_name: str
    success: bool
    error: str | None = None

async def dispatch(self, names: tuple[str, ...], message: ChannelMessage) -> tuple[DeliveryResult, ...]:
    """并发投递多个 Channel，并保留每个目标的独立结果。"""
    async def deliver(name: str) -> DeliveryResult:
        try:
            return await self._registry.get(name).sender.send(message)
        except Exception:
            log.exception("channel_delivery_failed", channel=name, alert_id=message.alert_id)
            return DeliveryResult(channel_name=name, success=False, error="delivery failed")
    return tuple(await asyncio.gather(*(deliver(name) for name in names)))
```

Use a frozen dataclass `ChannelSpec(name, sender)`. Define `ChannelRouter` as a Protocol with `async route(self, alert: Alert, result: AgentResult) -> tuple[str, ...]`; do not add a rule engine or concrete external sender.

- [ ] **Step 4: Run tests and commit**

Run: `poetry run python -m unittest tests.channels.test_dispatcher -v`

Expected: PASS.

```bash
git add src/python_base/channels src/python_base/common/codes.py tests/channels
git commit -m "feat(channel): 增加路由与独立投递边界"
```

### Task 5: Alert Pipeline and Worker

**Files:**
- Create: `src/python_base/alerts/pipeline.py`
- Create: `src/python_base/alerts/worker.py`
- Create: `tests/alerts/test_pipeline.py`
- Create: `tests/alerts/test_worker.py`

**Interfaces:**
- Produces: `AlertPipeline.process(alert) -> AlertProcessingResult`.
- Produces: `AlertWorker.run_once() -> AlertProcessingResult`.

- [ ] **Step 1: Write failing pipeline/worker tests**

Verify the call order `converge → Agent dispatch → Channel route/dispatch + Record submit`, one Agent call per converged Alert, raw events reach Record, RecordSink failure is logged but does not change result/deliveries, Channel failure does not prevent Record submission, Queue acknowledgment happens only after processing, and processing failure calls `reject` instead of `acknowledge`.

- [ ] **Step 2: Verify failure**

Run: `poetry run python -m unittest tests.alerts.test_pipeline tests.alerts.test_worker -v`

Expected: FAIL because pipeline and worker are missing.

- [ ] **Step 3: Implement pipeline with independent post-analysis branches**

Add immutable `AlertAnalysis(alert, agent_result, deliveries)` and `AlertProcessingResult(analyses)` models to `alerts/models.py`; `AlertPipeline.process` returns one `AlertAnalysis` for every Alert emitted by the converger.

```python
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
    channel_names = await self._router.route(alert, result)
    deliveries_task = asyncio.create_task(self._dispatcher.dispatch(channel_names, message))
    record_task = asyncio.create_task(self._submit_record(record))
    deliveries, _ = await asyncio.gather(deliveries_task, record_task)
    return AlertAnalysis(alert=alert, agent_result=result, deliveries=deliveries)
```

`_submit_record` catches and logs sink failures without raw Record content. If no sink is configured, it returns immediately without pretending persistence occurred. The pipeline returns one result per Alert emitted by the converger.

- [ ] **Step 4: Implement worker acknowledgment semantics**

```python
async def run_once(self) -> AlertProcessingResult:
    """消费一条 Alert，并根据处理结果确认或拒绝队列消息。"""
    alert = await self._queue.get()
    try:
        result = await self._pipeline.process(alert)
    except Exception as error:
        await self._queue.reject(alert.alert_id, type(error).__name__)
        raise
    await self._queue.acknowledge(alert.alert_id)
    return result
```

- [ ] **Step 5: Run tests and commit**

Run: `poetry run python -m unittest tests.alerts.test_pipeline tests.alerts.test_worker -v`

Expected: PASS.

```bash
git add src/python_base/alerts/pipeline.py src/python_base/alerts/worker.py tests/alerts
git commit -m "feat(alert): 增加分析处理流水线"
```

### Task 6: V1 Alert RESTful Endpoint and Final Verification

**Files:**
- Create: `src/python_base/service/alert.py`
- Create: `src/python_base/api/v1/__init__.py`
- Create: `src/python_base/api/v1/alerts.py`
- Create: `src/python_base/router/v1/alerts.py`
- Modify: `src/python_base/router/v1/root.py`
- Modify: `src/python_base/main.py`
- Create: `tests/api/v1/test_alerts.py`
- Modify: `README.md`

**Interfaces:**
- Produces: `POST {route_prefix}/v1/alerts`.
- Produces: `AlertReceipt(alert_id: str)` in `ApiResponse`, with no status field.
- Consumes: injected `WebhookAdapterRegistry`, `AlertNormalizer`, and `AlertQueue | None`.

- [ ] **Step 1: Write failing endpoint tests**

```python
class AlertEndpointTest(unittest.IsolatedAsyncioTestCase):
    async def test_enqueue_success_returns_receipt_without_status(self):
        app = create_app(settings, alert_dependencies=make_alert_dependencies(fake_queue))
        response = await asgi_request(
            app, "POST", "/api/v1/alerts",
            json_body={"source": "monitor", "payload": {"title": "CPU", "severity": "critical"}},
        )
        self.assertEqual(response.status, 200)
        self.assertEqual(response.json["code"], 100000)
        self.assertEqual(set(response.json["data"]), {"alert_id"})
```

Also test configurable prefix, missing source `116001`, missing Queue `114001`, enqueue failure, validation `100001`, `/health` unchanged, and `/api/v2/alerts` returns body code `100002`.

- [ ] **Step 2: Verify failure**

Run: `poetry run python -m unittest tests.api.v1.test_alerts -v`

Expected: FAIL because the endpoint is missing.

- [ ] **Step 3: Implement Service and API objects**

```python
class AlertService:
    """把入站载荷转换为标准 Alert，并在队列确认后返回接收凭据。"""

    async def receive(self, envelope: WebhookEnvelope) -> Alert:
        if self._queue is None:
            raise AppException(ResponseCode.ALERT_QUEUE_NOT_CONFIGURED)
        draft = self._adapters.get(envelope.source).decode(envelope)
        alert = self._normalizer.normalize(draft, envelope.request_id)
        await self._queue.enqueue(alert)
        return alert

class AlertAPI:
    async def create(self, request: AlertRequest) -> ApiResponse[AlertReceipt]:
        alert = await self._service.receive(request.to_envelope())
        return ApiResponse[AlertReceipt].success(AlertReceipt(alert_id=alert.alert_id))
```

`AlertReceipt` has only `alert_id`. Do not add `status`, accepted flags, or HTTP `202`.

- [ ] **Step 4: Register V1 route and explicit dependencies**

Register with `add_api_route("/alerts", alert_api.create, methods=["POST"], response_model=ApiResponse[AlertReceipt])`. Add an `AlertDependencies` frozen dataclass passed optionally to `create_app`; the default uses an empty adapter registry and no Queue so startup/health succeed while Alert requests fail explicitly.

- [ ] **Step 5: Run complete project verification**

Run:

```bash
poetry check
poetry run python -m compileall src
poetry run python -m unittest discover -s tests
```

Expected: all commands exit `0`; no test performs network, model, database, or external delivery I/O.

- [ ] **Step 6: Update README and commit**

Document the Alert request shape, HTTP `200` plus business-code behavior, required queue injection, V1 prefix, no concrete convergence/Channel/Record storage, and raw Record security responsibility.

```bash
git add src/python_base/service/alert.py src/python_base/api/v1 src/python_base/router/v1 src/python_base/main.py tests/api/v1 README.md
git commit -m "feat(alert): 增加 V1 Alert 接收接口"
```
