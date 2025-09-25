# app/services/redis_service.py
"""
Production-ready Redis service with connection pooling, health monitoring,
error handling, and comprehensive Redis operations.
"""

import asyncio
import json
import os
from typing import Any, Dict, List, Optional, Union
from datetime import datetime, timedelta

import redis.asyncio as redis
from redis.exceptions import ConnectionError, TimeoutError, RedisError

from app.config import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)


logger.info(f"Redis config: host={settings.redis.host}, port={settings.redis.port}")
logger.info(f"REDIS_URL environment variable: {os.getenv('REDIS_URL')}")

class RedisConnectionError(Exception):
    """Raised when Redis connection fails."""
    pass


class RedisOperationError(Exception):
    """Raised when Redis operation fails."""
    pass


class RedisService:
    """
    Production-ready Redis service with connection pooling, health monitoring,
    and comprehensive error handling.
    """

    _client: Optional[redis.Redis] = None
    _connection_pool: Optional[redis.ConnectionPool] = None
    _is_connected: bool = False
    _last_health_check: Optional[datetime] = None
    _health_check_task: Optional[asyncio.Task] = None

    @classmethod
    async def initialize(cls) -> None:
        """
        Initialize Redis connection with connection pooling and health monitoring.

        Raises:
            RedisConnectionError: If initial connection fails
        """
        if cls._is_connected:
            logger.warning("Redis service already initialized")
            return

        try:
            logger.info("Initializing Redis service...")

            # Create connection pool
            cls._connection_pool = redis.ConnectionPool(
                host=settings.redis.host,
                port=settings.redis.port,
                db=settings.redis.db,
                password=settings.redis.password.get_secret_value() if settings.redis.password else None,
                socket_timeout=settings.redis.socket_timeout,
                socket_connect_timeout=settings.redis.socket_connect_timeout,
                max_connections=settings.redis.connection_pool_max_connections,
                retry_on_timeout=settings.redis.retry_on_timeout,
                encoding='utf-8',
                decode_responses=True,
            )

            # Create Redis client
            cls._client = redis.Redis(connection_pool=cls._connection_pool)

            # Test connection
            await cls._test_connection()

            # Start health monitoring
            cls._start_health_monitoring()

            cls._is_connected = True
            logger.info(f"Redis service initialized successfully - {settings.redis.host}:{settings.redis.port}")

        except Exception as e:
            logger.error(f"Failed to initialize Redis service: {e}")
            await cls._cleanup_resources()
            raise RedisConnectionError(f"Redis initialization failed: {e}") from e

    @classmethod
    async def cleanup(cls) -> None:
        """Clean up Redis connections and resources gracefully."""
        logger.info("Cleaning up Redis service...")

        try:
            # Stop health monitoring
            if cls._health_check_task and not cls._health_check_task.done():
                cls._health_check_task.cancel()
                try:
                    await cls._health_check_task
                except asyncio.CancelledError:
                    pass

            await cls._cleanup_resources()

            cls._is_connected = False
            logger.info("Redis service cleanup completed")

        except Exception as e:
            logger.error(f"Error during Redis cleanup: {e}")

    @classmethod
    async def _cleanup_resources(cls) -> None:
        """Clean up Redis client and connection pool."""
        # Close client connection
        if cls._client:
            try:
                await cls._client.aclose()
            except Exception as e:
                logger.warning(f"Error closing Redis client: {e}")
            finally:
                cls._client = None

        # Close connection pool
        if cls._connection_pool:
            try:
                await cls._connection_pool.aclose()
            except Exception as e:
                logger.warning(f"Error closing Redis connection pool: {e}")
            finally:
                cls._connection_pool = None

    @classmethod
    async def _test_connection(cls) -> None:
        """Test Redis connection with a simple ping."""
        if not cls._client:
            raise RedisConnectionError("Redis client not initialized")

        try:
            result = await cls._client.ping()
            if not result:
                raise RedisConnectionError("Redis ping failed")
            logger.debug("Redis connection test successful")
        except Exception as e:
            raise RedisConnectionError(f"Redis connection test failed: {e}") from e

    @classmethod
    def _start_health_monitoring(cls) -> None:
        """Start background health monitoring task."""
        cls._health_check_task = asyncio.create_task(cls._health_monitor())

    @classmethod
    async def _health_monitor(cls) -> None:
        """Background task to monitor Redis connection health."""
        while cls._is_connected:
            try:
                await asyncio.sleep(settings.redis.health_check_interval)

                if cls._client:
                    await cls._client.ping()
                    cls._last_health_check = datetime.utcnow()
                    logger.debug("Redis health check passed")

            except asyncio.CancelledError:
                logger.debug("Redis health monitoring cancelled")
                break
            except Exception as e:
                logger.warning(f"Redis health check failed: {e}")
                # Could implement reconnection logic here if needed

    @classmethod
    def _ensure_connected(cls) -> None:
        """Ensure Redis service is connected before operations."""
        if not cls._is_connected or not cls._client:
            raise RedisConnectionError("Redis service not connected. Call initialize() first.")

    @classmethod
    async def get(cls, key: str) -> Optional[str]:
        """
        Get value by key from Redis.

        Args:
            key: Redis key

        Returns:
            Value as string or None if key doesn't exist

        Raises:
            RedisOperationError: If operation fails
        """
        cls._ensure_connected()

        try:
            result = await cls._client.get(key)
            logger.debug(f"Redis GET: {key} -> {'found' if result else 'not found'}")
            return result
        except RedisError as e:
            logger.error(f"Redis GET operation failed for key '{key}': {e}")
            raise RedisOperationError(f"Failed to get key '{key}': {e}") from e

    @classmethod
    async def set(
            cls,
            key: str,
            value: str,
            expire: Optional[int] = None
    ) -> bool:
        """
        Set key-value pair in Redis with optional expiration.

        Args:
            key: Redis key
            value: Value to store
            expire: Expiration time in seconds

        Returns:
            True if successful

        Raises:
            RedisOperationError: If operation fails
        """
        cls._ensure_connected()

        try:
            result = await cls._client.set(key, value, ex=expire)
            logger.debug(f"Redis SET: {key} (expire: {expire}s) -> {'success' if result else 'failed'}")
            return bool(result)
        except RedisError as e:
            logger.error(f"Redis SET operation failed for key '{key}': {e}")
            raise RedisOperationError(f"Failed to set key '{key}': {e}") from e

    @classmethod
    async def delete(cls, *keys: str) -> int:
        """
        Delete one or more keys from Redis.

        Args:
            keys: Keys to delete

        Returns:
            Number of keys deleted

        Raises:
            RedisOperationError: If operation fails
        """
        cls._ensure_connected()

        try:
            result = await cls._client.delete(*keys)
            logger.debug(f"Redis DELETE: {keys} -> {result} deleted")
            return result
        except RedisError as e:
            logger.error(f"Redis DELETE operation failed for keys {keys}: {e}")
            raise RedisOperationError(f"Failed to delete keys {keys}: {e}") from e

    @classmethod
    async def exists(cls, key: str) -> bool:
        """
        Check if key exists in Redis.

        Args:
            key: Redis key to check

        Returns:
            True if key exists

        Raises:
            RedisOperationError: If operation fails
        """
        cls._ensure_connected()

        try:
            result = await cls._client.exists(key)
            logger.debug(f"Redis EXISTS: {key} -> {bool(result)}")
            return bool(result)
        except RedisError as e:
            logger.error(f"Redis EXISTS operation failed for key '{key}': {e}")
            raise RedisOperationError(f"Failed to check existence of key '{key}': {e}") from e

    @classmethod
    async def expire(cls, key: str, seconds: int) -> bool:
        """
        Set expiration time for a key.

        Args:
            key: Redis key
            seconds: Expiration time in seconds

        Returns:
            True if expiration was set

        Raises:
            RedisOperationError: If operation fails
        """
        cls._ensure_connected()

        try:
            result = await cls._client.expire(key, seconds)
            logger.debug(f"Redis EXPIRE: {key} -> {seconds}s -> {'success' if result else 'failed'}")
            return bool(result)
        except RedisError as e:
            logger.error(f"Redis EXPIRE operation failed for key '{key}': {e}")
            raise RedisOperationError(f"Failed to set expiration for key '{key}': {e}") from e

    @classmethod
    async def get_json(cls, key: str) -> Optional[Dict[str, Any]]:
        """
        Get JSON value by key from Redis.

        Args:
            key: Redis key

        Returns:
            Parsed JSON object or None if key doesn't exist

        Raises:
            RedisOperationError: If operation fails or JSON is invalid
        """
        value = await cls.get(key)
        if value is None:
            return None

        try:
            return json.loads(value)
        except json.JSONDecodeError as e:
            logger.error(f"Failed to parse JSON for key '{key}': {e}")
            raise RedisOperationError(f"Invalid JSON in key '{key}': {e}") from e

    @classmethod
    async def set_json(
            cls,
            key: str,
            value: Dict[str, Any],
            expire: Optional[int] = None
    ) -> bool:
        """
        Set JSON value in Redis with optional expiration.

        Args:
            key: Redis key
            value: JSON-serializable object
            expire: Expiration time in seconds

        Returns:
            True if successful

        Raises:
            RedisOperationError: If operation fails
        """
        try:
            json_value = json.dumps(value)
            return await cls.set(key, json_value, expire)
        except (TypeError, ValueError) as e:
            logger.error(f"Failed to serialize JSON for key '{key}': {e}")
            raise RedisOperationError(f"Failed to serialize JSON for key '{key}': {e}") from e

    @classmethod
    async def increment(cls, key: str, amount: int = 1) -> int:
        """
        Increment a numeric value in Redis.

        Args:
            key: Redis key
            amount: Amount to increment by

        Returns:
            New value after increment

        Raises:
            RedisOperationError: If operation fails
        """
        cls._ensure_connected()

        try:
            result = await cls._client.incrby(key, amount)
            logger.debug(f"Redis INCRBY: {key} by {amount} -> {result}")
            return result
        except RedisError as e:
            logger.error(f"Redis INCRBY operation failed for key '{key}': {e}")
            raise RedisOperationError(f"Failed to increment key '{key}': {e}") from e

    @classmethod
    async def get_keys(cls, pattern: str = "*") -> List[str]:
        """
        Get all keys matching a pattern.

        Args:
            pattern: Key pattern (use with caution in production)

        Returns:
            List of matching keys

        Raises:
            RedisOperationError: If operation fails
        """
        cls._ensure_connected()

        try:
            keys = await cls._client.keys(pattern)
            logger.debug(f"Redis KEYS: {pattern} -> {len(keys)} keys found")
            return keys
        except RedisError as e:
            logger.error(f"Redis KEYS operation failed for pattern '{pattern}': {e}")
            raise RedisOperationError(f"Failed to get keys with pattern '{pattern}': {e}") from e

    @classmethod
    async def flush_all(cls) -> bool:
        """
        Clear all keys in the current database (use with extreme caution).

        Returns:
            True if successful

        Raises:
            RedisOperationError: If operation fails
        """
        cls._ensure_connected()

        try:
            result = await cls._client.flushdb()
            logger.warning("Redis FLUSHDB executed - all keys deleted")
            return bool(result)
        except RedisError as e:
            logger.error(f"Redis FLUSHDB operation failed: {e}")
            raise RedisOperationError(f"Failed to flush database: {e}") from e

    @classmethod
    async def get_info(cls) -> Dict[str, Any]:
        """
        Get Redis server information.

        Returns:
            Redis server info dictionary

        Raises:
            RedisOperationError: If operation fails
        """
        cls._ensure_connected()

        try:
            info = await cls._client.info()
            logger.debug("Redis INFO retrieved")
            return info
        except RedisError as e:
            logger.error(f"Redis INFO operation failed: {e}")
            raise RedisOperationError(f"Failed to get Redis info: {e}") from e

    @classmethod
    def get_connection_status(cls) -> Dict[str, Any]:
        """
        Get current connection status and health information.

        Returns:
            Connection status information
        """
        return {
            "connected": cls._is_connected,
            "client_exists": cls._client is not None,
            "pool_exists": cls._connection_pool is not None,
            "last_health_check": cls._last_health_check.isoformat() if cls._last_health_check else None,
            "health_monitoring_active": cls._health_check_task is not None and not cls._health_check_task.done(),
            "redis_config": {
                "host": settings.redis.host,
                "port": settings.redis.port,
                "db": settings.redis.db,
            }
        }