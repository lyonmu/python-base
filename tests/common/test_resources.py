import asyncio
import importlib
import unittest
from unittest.mock import AsyncMock, patch

from pydantic import SecretStr

from python_base.common import resources as resources_module
from python_base.common.codes import ResponseCode
from python_base.common.exceptions import AppException
from python_base.config.models import AppSettings


class RedisManagerTest(unittest.IsolatedAsyncioTestCase):
    async def test_client_is_created_lazily_once_for_concurrent_first_access(self):
        client = AsyncMock()
        with patch.object(
            resources_module.Redis, "from_url", return_value=client
        ) as create:
            manager = resources_module.RedisManager(
                SecretStr("redis://localhost:6379/0"), enabled=True
            )
            create.assert_not_called()

            first, second = await asyncio.gather(manager.get(), manager.get())

        self.assertIs(first, client)
        self.assertIs(second, client)
        create.assert_called_once_with("redis://localhost:6379/0")

    async def test_disabled_client_raises_resource_not_configured(self):
        manager = resources_module.RedisManager(None, enabled=False)

        with self.assertRaises(AppException) as raised:
            await manager.get()

        self.assertIs(
            raised.exception.response_code, ResponseCode.RESOURCE_NOT_CONFIGURED
        )

    async def test_close_is_idempotent(self):
        client = AsyncMock()
        with patch.object(resources_module.Redis, "from_url", return_value=client):
            manager = resources_module.RedisManager(
                SecretStr("redis://localhost:6379/0"), enabled=True
            )
            await manager.get()

            await manager.close()
            await manager.close()

        client.aclose.assert_awaited_once_with()


class AsyncDatabaseTest(unittest.IsolatedAsyncioTestCase):
    async def test_engine_is_created_lazily_once_for_concurrent_first_access(self):
        engine = AsyncMock()
        with patch.object(
            resources_module, "create_async_engine", return_value=engine
        ) as create:
            database = resources_module.AsyncDatabase(
                SecretStr("sqlite+aiosqlite:///:memory:"), enabled=True
            )
            create.assert_not_called()

            first, second = await asyncio.gather(
                database.get_engine(), database.get_engine()
            )

        self.assertIs(first, engine)
        self.assertIs(second, engine)
        create.assert_called_once_with("sqlite+aiosqlite:///:memory:")

    async def test_disabled_engine_raises_resource_not_configured(self):
        database = resources_module.AsyncDatabase(None, enabled=False)

        with self.assertRaises(AppException) as raised:
            await database.get_engine()

        self.assertIs(
            raised.exception.response_code, ResponseCode.RESOURCE_NOT_CONFIGURED
        )

    async def test_close_is_idempotent(self):
        engine = AsyncMock()
        with patch.object(
            resources_module, "create_async_engine", return_value=engine
        ):
            database = resources_module.AsyncDatabase(
                SecretStr("sqlite+aiosqlite:///:memory:"), enabled=True
            )
            await database.get_engine()

            await database.close()
            await database.close()

        engine.dispose.assert_awaited_once_with()


class ApplicationResourcesTest(unittest.IsolatedAsyncioTestCase):
    def test_module_import_and_container_construction_create_no_connectors(self):
        try:
            with (
                patch("redis.asyncio.Redis.from_url") as create_redis,
                patch(
                    "sqlalchemy.ext.asyncio.create_async_engine"
                ) as create_engine,
            ):
                importlib.reload(resources_module)
                resources_module.ApplicationResources()
        finally:
            importlib.reload(resources_module)

        create_redis.assert_not_called()
        create_engine.assert_not_called()

    async def test_configure_selects_sqlite_when_mysql_is_disabled(self):
        application_resources = resources_module.ApplicationResources()
        settings = AppSettings(
            redis={"enabled": True, "url": "redis://localhost:6379/0"},
            database={
                "mysql_enabled": False,
                "url": "sqlite+aiosqlite:///:memory:",
            },
        )
        redis_client = AsyncMock()
        sqlite_engine = AsyncMock()
        with (
            patch.object(
                resources_module.Redis, "from_url", return_value=redis_client
            ),
            patch.object(
                resources_module,
                "create_async_engine",
                return_value=sqlite_engine,
            ),
        ):
            application_resources.configure(settings)

            self.assertIs(await application_resources.redis.get(), redis_client)
            self.assertIs(
                await application_resources.sqlite.get_engine(), sqlite_engine
            )
            with self.assertRaises(AppException):
                await application_resources.mysql.get_engine()

    async def test_configure_selects_mysql_when_enabled(self):
        application_resources = resources_module.ApplicationResources()
        settings = AppSettings(
            database={
                "mysql_enabled": True,
                "url": "mysql+asyncmy://user:password@localhost/app",
            }
        )
        engine = AsyncMock()
        with patch.object(
            resources_module, "create_async_engine", return_value=engine
        ):
            application_resources.configure(settings)

            self.assertIs(await application_resources.mysql.get_engine(), engine)
            with self.assertRaises(AppException):
                await application_resources.sqlite.get_engine()

    async def test_configure_rules_preserve_initialized_connectors(self):
        application_resources = resources_module.ApplicationResources()
        first = AppSettings(
            redis={"enabled": True, "url": "redis://localhost:6379/0"}
        )
        replacement = AppSettings(
            redis={"enabled": True, "url": "redis://localhost:6379/1"}
        )
        client = AsyncMock()
        with patch.object(
            resources_module.Redis, "from_url", return_value=client
        ) as create_redis:
            application_resources.configure(first)
            application_resources.configure(replacement)
            await application_resources.redis.get()

            application_resources.configure(replacement)
            with self.assertRaises(RuntimeError):
                application_resources.configure(first)

            await application_resources.close()
            application_resources.configure(first)
            create_redis.reset_mock()
            await application_resources.redis.get()

        create_redis.assert_called_once_with("redis://localhost:6379/0")


if __name__ == "__main__":
    unittest.main()
