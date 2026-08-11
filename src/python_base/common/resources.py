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
            self._client = None
            await client.aclose()

    def _is_initialized(self) -> bool:
        """返回客户端是否已经创建。"""
        return self._client is not None


class AsyncDatabase:
    """延迟创建并管理单个 SQLAlchemy 异步引擎。"""

    def __init__(self, url: SecretStr | None, enabled: bool) -> None:
        self._url = url
        self._enabled = enabled
        self._engine: AsyncEngine | None = None
        self._lock = asyncio.Lock()

    async def get_engine(self) -> AsyncEngine:
        """返回共享引擎，未配置时抛出统一业务异常。"""
        if not self._enabled or self._url is None:
            raise AppException(ResponseCode.RESOURCE_NOT_CONFIGURED)
        # 锁保护检查与赋值，使并发首次访问只能创建一个引擎。
        async with self._lock:
            if self._engine is None:
                self._engine = create_async_engine(self._url.get_secret_value())
            return self._engine

    async def close(self) -> None:
        """释放已创建的引擎；未创建或已释放时不执行操作。"""
        async with self._lock:
            if self._engine is None:
                return
            engine = self._engine
            self._engine = None
            await engine.dispose()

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

        database_url = settings.database.url
        self.redis = RedisManager(settings.redis.url, settings.redis.enabled)
        self.mysql = AsyncDatabase(
            database_url, enabled=settings.database.mysql_enabled
        )
        self.sqlite = AsyncDatabase(
            database_url, enabled=not settings.database.mysql_enabled
        )
        self._settings = settings

    async def close(self) -> None:
        """幂等关闭全部连接器，并恢复到可重新配置状态。"""
        await asyncio.gather(
            self.redis.close(),
            self.mysql.close(),
            self.sqlite.close(),
        )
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
