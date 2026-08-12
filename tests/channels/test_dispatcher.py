import asyncio
import inspect
import unittest
from dataclasses import FrozenInstanceError
from unittest.mock import patch

from pydantic import ValidationError

from python_base.agents.models import AgentResult
from python_base.alerts.models import Alert
from python_base.channels.dispatcher import ChannelDispatcher
from python_base.channels.models import (
    ChannelMessage,
    ChannelSender,
    ChannelSpec,
    DeliveryResult,
)
from python_base.channels.registry import ChannelRegistry
from python_base.channels.routing import ChannelRouter
from python_base.common.codes import ResponseCode
from python_base.common.exceptions import AppException


class SuccessfulSender:
    def __init__(self, name: str, calls: list[str] | None = None) -> None:
        self.name = name
        self.calls = calls if calls is not None else []

    async def send(self, message: ChannelMessage) -> DeliveryResult:
        self.calls.append(self.name)
        return DeliveryResult(channel_name=self.name, success=True)


class RaisingSender:
    def __init__(self, name: str, calls: list[str]) -> None:
        self.name = name
        self.calls = calls

    async def send(self, message: ChannelMessage) -> DeliveryResult:
        self.calls.append(self.name)
        raise RuntimeError("secret sender failure")


class BlockingSender:
    def __init__(self, name: str, started: asyncio.Event, release: asyncio.Event) -> None:
        self.name = name
        self.started = started
        self.release = release

    async def send(self, message: ChannelMessage) -> DeliveryResult:
        self.started.set()
        await self.release.wait()
        return DeliveryResult(channel_name=self.name, success=True)


class SignalingSender:
    def __init__(self, name: str, started: asyncio.Event) -> None:
        self.name = name
        self.started = started

    async def send(self, message: ChannelMessage) -> DeliveryResult:
        self.started.set()
        return DeliveryResult(channel_name=self.name, success=True)


class FakeRouter:
    async def route(self, alert: Alert, result: AgentResult) -> tuple[str, ...]:
        return ("ops",)


class ChannelContractTest(unittest.TestCase):
    def test_models_are_frozen(self):
        sender = SuccessfulSender("ops")
        spec = ChannelSpec(name="ops", sender=sender)
        message = ChannelMessage(alert_id="alert-1", analysis={"secret": "raw"})
        result = DeliveryResult(channel_name="ops", success=True)

        with self.assertRaises(FrozenInstanceError):
            spec.name = "other"
        with self.assertRaises(ValidationError):
            message.alert_id = "changed"
        with self.assertRaises(ValidationError):
            result.success = False

    def test_sender_protocol_is_runtime_checkable_and_async(self):
        method = ChannelSender.send
        parameters = inspect.signature(method).parameters

        self.assertIsInstance(SuccessfulSender("ops"), ChannelSender)
        self.assertTrue(inspect.iscoroutinefunction(method))
        self.assertEqual(tuple(parameters), ("self", "message"))
        self.assertIs(parameters["message"].annotation, ChannelMessage)
        self.assertIs(inspect.signature(method).return_annotation, DeliveryResult)

    def test_router_protocol_is_runtime_checkable_and_async(self):
        method = ChannelRouter.route
        parameters = inspect.signature(method).parameters

        self.assertIsInstance(FakeRouter(), ChannelRouter)
        self.assertTrue(inspect.iscoroutinefunction(method))
        self.assertEqual(tuple(parameters), ("self", "alert", "result"))
        self.assertIs(parameters["alert"].annotation, Alert)
        self.assertIs(parameters["result"].annotation, AgentResult)
        self.assertEqual(
            inspect.signature(method).return_annotation,
            tuple[str, ...],
        )


class ChannelRegistryTest(unittest.TestCase):
    def test_registers_and_gets_unique_channel(self):
        registry = ChannelRegistry()
        spec = ChannelSpec(name="ops", sender=SuccessfulSender("ops"))

        registry.register(spec)

        self.assertIs(registry.get("ops"), spec)

    def test_duplicate_name_fails_with_explicit_code(self):
        registry = ChannelRegistry()
        registry.register(ChannelSpec(name="ops", sender=SuccessfulSender("ops")))

        with self.assertRaises(AppException) as context:
            registry.register(ChannelSpec(name="ops", sender=SuccessfulSender("ops")))

        self.assertIs(
            context.exception.response_code,
            ResponseCode.CHANNEL_ALREADY_REGISTERED,
        )
        self.assertEqual(context.exception.response_code.code, 115002)

    def test_missing_name_fails_with_explicit_code_and_name(self):
        with self.assertRaises(AppException) as context:
            ChannelRegistry().get("missing")

        self.assertIs(context.exception.response_code, ResponseCode.CHANNEL_NOT_FOUND)
        self.assertEqual(context.exception.data, {"name": "missing"})


class ChannelDispatcherTest(unittest.IsolatedAsyncioTestCase):
    async def test_delivers_concurrently_and_preserves_requested_result_order(self):
        registry = ChannelRegistry()
        slow_started = asyncio.Event()
        release_slow = asyncio.Event()
        fast_started = asyncio.Event()
        registry.register(
            ChannelSpec(
                name="slow",
                sender=BlockingSender("slow", slow_started, release_slow),
            )
        )
        registry.register(
            ChannelSpec(name="fast", sender=SignalingSender("fast", fast_started))
        )
        message = ChannelMessage(alert_id="alert-1", analysis="private analysis")

        dispatch = asyncio.create_task(
            ChannelDispatcher(registry).dispatch(("slow", "fast"), message)
        )
        await asyncio.wait_for(slow_started.wait(), timeout=1)
        await asyncio.wait_for(fast_started.wait(), timeout=1)
        self.assertFalse(dispatch.done())
        release_slow.set()
        results = await dispatch

        self.assertEqual([result.channel_name for result in results], ["slow", "fast"])

    async def test_sender_failure_is_isolated_and_logs_only_safe_metadata(self):
        calls: list[str] = []
        registry = ChannelRegistry()
        registry.register(ChannelSpec("broken", RaisingSender("broken", calls)))
        registry.register(ChannelSpec("ops", SuccessfulSender("ops", calls)))
        message = ChannelMessage(
            alert_id="alert-1",
            analysis={"raw_record": "must-not-be-logged"},
        )

        with patch("python_base.channels.dispatcher.log") as channel_log:
            results = await ChannelDispatcher(registry).dispatch(
                ("broken", "ops"), message
            )

        self.assertCountEqual(calls, ["broken", "ops"])
        self.assertEqual(
            results,
            (
                DeliveryResult(
                    channel_name="broken",
                    success=False,
                    error="delivery failed",
                ),
                DeliveryResult(channel_name="ops", success=True),
            ),
        )
        channel_log.error.assert_called_once_with(
            "channel_delivery_failed",
            channel="broken",
            alert_id="alert-1",
        )
        logged_call = str(channel_log.error.call_args)
        self.assertNotIn("analysis", logged_call)
        self.assertNotIn("raw_record", logged_call)
        self.assertNotIn("must-not-be-logged", logged_call)

    async def test_mismatched_sender_result_becomes_delivery_failure(self):
        registry = ChannelRegistry()
        registry.register(ChannelSpec("ops", SuccessfulSender("other")))

        result = await ChannelDispatcher(registry).dispatch(
            ("ops",),
            ChannelMessage(alert_id="alert-1", analysis=None),
        )

        self.assertEqual(
            result,
            (
                DeliveryResult(
                    channel_name="ops",
                    success=False,
                    error="delivery failed",
                ),
            ),
        )


if __name__ == "__main__":
    unittest.main()
