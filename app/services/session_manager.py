# app/services/session_manager.py
"""
Production-ready session management service with Redis persistence,
automatic expiration, and comprehensive session lifecycle management.
"""

import asyncio
from datetime import datetime, timedelta
from typing import Dict, List, Optional, Set
import uuid

from app.config import settings
from app.models.session import Session
from app.services.redis_service import RedisService, RedisOperationError
from app.utils.logger import get_logger

logger = get_logger(__name__)


class SessionError(Exception):
    """Base exception for session operations."""
    pass


class SessionNotFoundError(SessionError):
    """Raised when a session is not found."""
    pass


class SessionLimitExceededError(SessionError):
    """Raised when session limit is exceeded."""
    pass


class SessionExpiredError(SessionError):
    """Raised when a session has expired."""
    pass


class SessionManager:
    """
    Production-ready session management with Redis persistence,
    automatic expiration, and comprehensive lifecycle management.
    """

    # Class-level tracking for active sessions
    _active_sessions: Set[str] = set()
    _cleanup_task: Optional[asyncio.Task] = None
    _is_initialized: bool = False

    # Redis key prefixes
    SESSION_PREFIX = "session:"
    SESSION_METADATA_PREFIX = "session_meta:"
    ACTIVE_SESSIONS_KEY = "active_sessions"

    @classmethod
    async def initialize(cls) -> None:
        """
        Initialize the session manager with Redis persistence and cleanup tasks.

        Raises:
            SessionError: If initialization fails
        """
        if cls._is_initialized:
            logger.warning("SessionManager already initialized")
            return

        try:
            logger.info("Initializing SessionManager...")

            # Ensure Redis is available
            if not RedisService._is_connected:
                raise SessionError("Redis service must be initialized before SessionManager")

            # Load existing active sessions from Redis
            await cls._load_active_sessions()

            # Start cleanup task
            cls._start_cleanup_task()

            cls._is_initialized = True
            logger.info(f"SessionManager initialized with {len(cls._active_sessions)} existing sessions")

        except Exception as e:
            logger.error(f"Failed to initialize SessionManager: {e}")
            raise SessionError(f"SessionManager initialization failed: {e}") from e

    @classmethod
    async def cleanup(cls) -> None:
        """Clean up session manager resources and background tasks."""
        logger.info("Cleaning up SessionManager...")

        try:
            # Stop cleanup task
            if cls._cleanup_task and not cls._cleanup_task.done():
                cls._cleanup_task.cancel()
                try:
                    await cls._cleanup_task
                except asyncio.CancelledError:
                    pass

            # Clear active sessions tracking
            cls._active_sessions.clear()

            cls._is_initialized = False
            logger.info("SessionManager cleanup completed")

        except Exception as e:
            logger.error(f"Error during SessionManager cleanup: {e}")

    @classmethod
    async def _load_active_sessions(cls) -> None:
        """Load active session IDs from Redis."""
        try:
            session_ids = await RedisService.get_keys(f"{cls.SESSION_PREFIX}*")
            cls._active_sessions = {
                session_id.replace(cls.SESSION_PREFIX, "")
                for session_id in session_ids
            }
            logger.debug(f"Loaded {len(cls._active_sessions)} active sessions from Redis")
        except RedisOperationError as e:
            logger.warning(f"Failed to load active sessions from Redis: {e}")
            cls._active_sessions = set()

    @classmethod
    def _start_cleanup_task(cls) -> None:
        """Start background task for session cleanup."""
        cls._cleanup_task = asyncio.create_task(cls._session_cleanup_worker())

    @classmethod
    async def _session_cleanup_worker(cls) -> None:
        """Background worker to clean up expired sessions."""
        cleanup_interval = 300  # 5 minutes

        while cls._is_initialized:
            try:
                await asyncio.sleep(cleanup_interval)
                await cls._cleanup_expired_sessions()
            except asyncio.CancelledError:
                logger.debug("Session cleanup worker cancelled")
                break
            except Exception as e:
                logger.error(f"Error in session cleanup worker: {e}")

    @classmethod
    async def _cleanup_expired_sessions(cls) -> None:
        """Clean up expired sessions from Redis and memory."""
        try:
            expired_count = 0
            sessions_to_remove = []

            for session_id in list(cls._active_sessions):
                session = await cls._get_session_from_redis(session_id)
                if session is None:
                    # Session not found in Redis, remove from active tracking
                    sessions_to_remove.append(session_id)
                    expired_count += 1
                elif cls._is_session_expired(session):
                    # Session expired, clean it up
                    await cls._remove_session_from_redis(session_id)
                    sessions_to_remove.append(session_id)
                    expired_count += 1

            # Remove from active tracking
            for session_id in sessions_to_remove:
                cls._active_sessions.discard(session_id)

            if expired_count > 0:
                logger.info(f"Cleaned up {expired_count} expired sessions")

        except Exception as e:
            logger.error(f"Error during session cleanup: {e}")

    @classmethod
    def _is_session_expired(cls, session: Session) -> bool:
        """Check if a session has expired based on its last activity."""
        if not hasattr(session, 'last_activity') or not session.last_activity:
            return False

        session_timeout = timedelta(seconds=settings.ws_connection_timeout)
        return datetime.utcnow() - session.last_activity > session_timeout

    @classmethod
    def _ensure_initialized(cls) -> None:
        """Ensure SessionManager is initialized before operations."""
        if not cls._is_initialized:
            raise SessionError("SessionManager not initialized. Call initialize() first.")

    @classmethod
    async def create_session(
            cls,
            session: Optional[Session] = None,
            **session_kwargs
    ) -> Session:
        """
        Create a new session with Redis persistence.

        Args:
            session: Pre-created session object, or None to create new
            **session_kwargs: Additional arguments for session creation

        Returns:
            Created session object

        Raises:
            SessionLimitExceededError: If session limit exceeded
            SessionError: If session creation fails
        """
        cls._ensure_initialized()

        try:
            # Check session limits
            if len(cls._active_sessions) >= settings.processing.max_concurrent_sessions:
                raise SessionLimitExceededError(
                    f"Maximum session limit ({settings.processing.max_concurrent_sessions}) exceeded"
                )

            # Create session if not provided
            if session is None:
                session_id = str(uuid.uuid4())
                session = Session(id=session_id, **session_kwargs)

            # Update session metadata
            session.created_at = datetime.utcnow()
            session.last_activity = datetime.utcnow()

            # Store in Redis with expiration
            await cls._store_session_in_redis(session)

            # Add to active tracking
            cls._active_sessions.add(session.id)

            logger.info(f"Created session: {session.id}")
            logger.debug(f"Total active sessions: {len(cls._active_sessions)}")

            return session

        except SessionLimitExceededError:
            raise
        except Exception as e:
            logger.error(f"Failed to create session: {e}")
            raise SessionError(f"Session creation failed: {e}") from e

    @classmethod
    async def get_session(cls, session_id: str) -> Session:
        """
        Retrieve a session by ID.

        Args:
            session_id: Session identifier

        Returns:
            Session object

        Raises:
            SessionNotFoundError: If session not found
            SessionExpiredError: If session has expired
        """
        cls._ensure_initialized()

        try:
            session = await cls._get_session_from_redis(session_id)

            if session is None:
                # Remove from active tracking if present
                cls._active_sessions.discard(session_id)
                raise SessionNotFoundError(f"Session not found: {session_id}")

            # Check if session expired
            if cls._is_session_expired(session):
                await cls.cleanup_session(session_id)
                raise SessionExpiredError(f"Session expired: {session_id}")

            # Update last activity
            session.last_activity = datetime.utcnow()
            await cls._store_session_in_redis(session)

            logger.debug(f"Retrieved session: {session_id}")
            return session

        except (SessionNotFoundError, SessionExpiredError):
            raise
        except Exception as e:
            logger.error(f"Failed to get session {session_id}: {e}")
            raise SessionError(f"Failed to retrieve session: {e}") from e

    @classmethod
    async def update_session(cls, session: Session) -> Session:
        """
        Update an existing session.

        Args:
            session: Session object with updates

        Returns:
            Updated session object

        Raises:
            SessionNotFoundError: If session not found
        """
        cls._ensure_initialized()

        try:
            # Verify session exists
            existing_session = await cls._get_session_from_redis(session.id)
            if existing_session is None:
                raise SessionNotFoundError(f"Session not found: {session.id}")

            # Update metadata
            session.last_activity = datetime.utcnow()

            # Store updated session
            await cls._store_session_in_redis(session)

            logger.debug(f"Updated session: {session.id}")
            return session

        except SessionNotFoundError:
            raise
        except Exception as e:
            logger.error(f"Failed to update session {session.id}: {e}")
            raise SessionError(f"Failed to update session: {e}") from e

    @classmethod
    async def cleanup_session(cls, session_id: str) -> bool:
        """
        Clean up a session by ID.

        Args:
            session_id: Session identifier

        Returns:
            True if session was cleaned up, False if not found
        """
        cls._ensure_initialized()

        try:
            # Remove from Redis
            removed = await cls._remove_session_from_redis(session_id)

            # Remove from active tracking
            cls._active_sessions.discard(session_id)

            if removed:
                logger.info(f"Cleaned up session: {session_id}")
            else:
                logger.debug(f"Session not found for cleanup: {session_id}")

            return removed

        except Exception as e:
            logger.error(f"Failed to cleanup session {session_id}: {e}")
            return False

    @classmethod
    async def get_active_sessions(cls) -> List[str]:
        """
        Get list of active session IDs.

        Returns:
            List of active session IDs
        """
        cls._ensure_initialized()
        return list(cls._active_sessions)

    @classmethod
    async def get_session_count(cls) -> int:
        """
        Get count of active sessions.

        Returns:
            Number of active sessions
        """
        cls._ensure_initialized()
        return len(cls._active_sessions)

    @classmethod
    async def session_exists(cls, session_id: str) -> bool:
        """
        Check if a session exists.

        Args:
            session_id: Session identifier

        Returns:
            True if session exists and is valid
        """
        cls._ensure_initialized()

        try:
            session = await cls._get_session_from_redis(session_id)
            return session is not None and not cls._is_session_expired(session)
        except Exception:
            return False

    @classmethod
    async def _store_session_in_redis(cls, session: Session) -> None:
        """Store session data in Redis with expiration."""
        try:
            session_key = f"{cls.SESSION_PREFIX}{session.id}"
            session_data = session.model_dump_json()

            # Store with TTL based on connection timeout
            expire_seconds = int(settings.ws_connection_timeout * 2)  # Extra buffer

            await RedisService.set(session_key, session_data, expire=expire_seconds)

        except RedisOperationError as e:
            raise SessionError(f"Failed to store session in Redis: {e}") from e

    @classmethod
    async def _get_session_from_redis(cls, session_id: str) -> Optional[Session]:
        """Retrieve session data from Redis."""
        try:
            session_key = f"{cls.SESSION_PREFIX}{session_id}"
            session_data = await RedisService.get(session_key)

            if session_data is None:
                return None

            return Session.model_validate_json(session_data)

        except RedisOperationError as e:
            logger.error(f"Failed to get session from Redis: {e}")
            return None
        except Exception as e:
            logger.error(f"Failed to parse session data: {e}")
            return None

    @classmethod
    async def _remove_session_from_redis(cls, session_id: str) -> bool:
        """Remove session data from Redis."""
        try:
            session_key = f"{cls.SESSION_PREFIX}{session_id}"
            deleted_count = await RedisService.delete(session_key)
            return deleted_count > 0

        except RedisOperationError as e:
            logger.error(f"Failed to remove session from Redis: {e}")
            return False

    @classmethod
    def get_manager_status(cls) -> Dict[str, any]:
        """
        Get current session manager status and statistics.

        Returns:
            Status information dictionary
        """
        return {
            "initialized": cls._is_initialized,
            "active_sessions": len(cls._active_sessions),
            "max_concurrent_sessions": settings.processing.max_concurrent_sessions,
            "cleanup_task_active": cls._cleanup_task is not None and not cls._cleanup_task.done(),
            "session_timeout_seconds": settings.ws_connection_timeout,
        }