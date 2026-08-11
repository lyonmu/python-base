import asyncio

from pydantic import SecretStr
from redis.asyncio import Redis
from sqlalchemy.ext.asyncio import AsyncEngine, create_async_engine

from python_base.common.codes import ResponseCode
from python_base.common.exceptions import AppException
from python_base.config.models import AppSettings


class RedisManager:
    """延迟创建并管理单个 Redis 异步客户端。"""

    def __init__(self, url: SecretStr | None, enabled: bool) -> None:
        self._url = url
        self._enabled = enabled
        self._client: Redis | None = None
        self._lock = asyncio.Lock()

    async def get(self) -> Redis:
        """返回共享客户端，未配置时抛出统一业务异常。"""
        if not self._enabled or self._url is None:
            raise AppException(ResponseCode.RESOURCE_NOT_CONFIGURED)
        # 首次并发访问必须在锁内再次判断，避免创建多个客户端。
        async with self._lock:
            if self._client is None:
                self._client = Redis.from_url(self._url.get_secret_value())
            return self._client

    async def close(self) -> None:
        """关闭已创建的客户端；未创建或已关闭时不执行操作。"""
        async with self._lock:
            if self._client is None:
                return
            client = self._client
            await client.aclose()
            # 释放成功后再清空，失败时保留句柄供下一次关闭重试。
            self._client = None

    def _is_initialized(self) -> bool:
        """返回客户端是否已经创建。"""
        return self._client is not None


class AsyncDatabase:
    """延迟创建并管理单个 SQLAlchemy 异步引擎。"""

    def __init__(
        self,
        url: SecretStr | None,
        enabled: bool,
        pool_size: int | None = None,
        max_overflow: int | None = None,
    ) -> None:
        self._url = url
        self._enabled = enabled
        self._engine_options = {
            key: value
            for key, value in (
                ("pool_size", pool_size),
                ("max_overflow", max_overflow),
            )
            if value is not None
        }
        self._engine: AsyncEngine | None = None
        self._lock = asyncio.Lock()

    async def get_engine(self) -> AsyncEngine:
        """返回共享引擎，未配置时抛出统一业务异常。"""
        if not self._enabled or self._url is None:
            raise AppException(ResponseCode.RESOURCE_NOT_CONFIGURED)
        # 锁保护检查与赋值，使并发首次访问只能创建一个引擎。
        async with self._lock:
            if self._engine is None:
                self._engine = create_async_engine(
                    self._url.get_secret_value(), **self._engine_options
                )
            return self._engine

    async def close(self) -> None:
        """释放已创建的引擎；未创建或已释放时不执行操作。"""
        async with self._lock:
            if self._engine is None:
                return
            engine = self._engine
            await engine.dispose()
            # dispose 失败时保留引擎，避免幂等关闭失去重试目标。
            self._engine = None

    def _is_initialized(self) -> bool:
        """返回引擎是否已经创建。"""
        return self._engine is not None


class ApplicationResources:
    """集中配置并管理应用共享的 Redis 与数据库资源。"""

    def __init__(self) -> None:
        self._settings: AppSettings | None = None
        self._reset_connectors()

    def configure(self, settings: AppSettings) -> None:
        """按配置替换未初始化的连接器，并保护正在使用的连接器。"""
        if settings == self._settings:
            return
        if self._has_initialized_connector():
            raise RuntimeError("initialized resources cannot be reconfigured")

        self.redis = RedisManager(settings.redis.url, settings.redis.enabled)
        self.mysql = AsyncDatabase(
            settings.database.mysql.url,
            enabled=settings.database.mysql.enabled,
            pool_size=settings.database.mysql.pool_size,
            max_overflow=settings.database.mysql.max_overflow,
        )
        self.sqlite = AsyncDatabase(
            settings.database.sqlite.url,
            enabled=settings.database.sqlite.enabled,
            pool_size=settings.database.sqlite.pool_size,
            max_overflow=settings.database.sqlite.max_overflow,
        )
        self._settings = settings

    async def close(self) -> None:
        """幂等关闭全部连接器，并恢复到可重新配置状态。"""
        results = await asyncio.gather(
            self.redis.close(),
            self.mysql.close(),
            self.sqlite.close(),
            return_exceptions=True,
        )
        failures = [result for result in results if isinstance(result, BaseException)]
        if failures:
            # 等待所有连接器完成关闭后再抛错，成功者保持已释放，失败者可重试。
            raise failures[0]
        self._settings = None
        self._reset_connectors()

    def _has_initialized_connector(self) -> bool:
        return any(
            connector._is_initialized()
            for connector in (self.redis, self.mysql, self.sqlite)
        )

    def _reset_connectors(self) -> None:
        self.redis = RedisManager(None, enabled=False)
        self.mysql = AsyncDatabase(None, enabled=False)
        self.sqlite = AsyncDatabase(None, enabled=False)


resources = ApplicationResources()
