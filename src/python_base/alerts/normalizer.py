from python_base.alerts.models import Alert
from python_base.common.ids import IdGenerator
from python_base.webhooks.models import AlertDraft


class AlertNormalizer:
    """为告警草稿分配标识并生成标准 Alert。"""

    def __init__(self, ids: IdGenerator) -> None:
        self._ids = ids

    def normalize(self, draft: AlertDraft, request_id: str | None = None) -> Alert:
        if not isinstance(draft, AlertDraft):
            raise TypeError("draft must be AlertDraft")
        return Alert(
            alert_id=self._ids.new(),
            request_id=request_id,
            source=draft.source,
            title=draft.title,
            severity=draft.severity,
            raw_payload=draft.payload,
        )
