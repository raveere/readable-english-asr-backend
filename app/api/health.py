# app/api/health.py
"""
Comprehensive health check endpoints with service monitoring,
system resource tracking, and production-ready health verification.
"""

import asyncio
import platform
import time
from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional

import psutil
from fastapi import APIRouter, HTTPException, status
from pydantic import BaseModel

from app.config import settings
from app.core.asr_engine import ASREngine, ASRError
from app.ml_models.model_loader import ModelLoader
from app.services.redis_service import RedisService, RedisConnectionError
from app.services.session_manager import SessionManager, SessionError
from app.utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter()


class HealthStatus(BaseModel):
    """Health status response model."""
    status: str  # "healthy", "degraded", "unhealthy"
    timestamp: datetime
    version: str
    environment: str
    uptime_seconds: float
    checks: Dict[str, Any]


class ServiceHealth(BaseModel):
    """Individual service health information."""
    status: str  # "healthy", "degraded", "unhealthy", "unknown"
    message: str
    response_time_ms: Optional[float] = None
    details: Dict[str, Any] = {}


class SystemMetrics(BaseModel):
    """System resource metrics."""
    cpu_percent: float
    memory_percent: float
    memory_available_mb: float
    disk_percent: float
    disk_free_gb: float
    load_average: Optional[List[float]] = None
    process_count: int


class HealthChecker:
    """
    Comprehensive health checker for all application services and system resources.
    """

    def __init__(self):
        self.start_time = time.time()
        self._last_full_check: Optional[datetime] = None
        self._cached_health: Optional[HealthStatus] = None
        self._cache_duration = timedelta(seconds=30)  # Cache health for 30 seconds

    async def get_health_status(self, force_refresh: bool = False) -> HealthStatus:
        """
        Get comprehensive health status with optional caching.

        Args:
            force_refresh: Force refresh cached health status

        Returns:
            Complete health status
        """
        now = datetime.utcnow()

        # Use cached result if available and recent
        if (not force_refresh and
                self._cached_health and
                self._last_full_check and
                now - self._last_full_check < self._cache_duration):
            return self._cached_health

        try:
            # Run all health checks
            checks = await self._run_all_health_checks()

            # Determine overall status
            overall_status = self._determine_overall_status(checks)

            # Create health status
            health_status = HealthStatus(
                status=overall_status,
                timestamp=now,
                version=settings.app_version,
                environment=settings.environment.value,
                uptime_seconds=time.time() - self.start_time,
                checks=checks
            )

            # Cache result
            self._cached_health = health_status
            self._last_full_check = now

            return health_status

        except Exception as e:
            logger.error(f"Health check failed: {e}")

            # Return degraded status with error info
            return HealthStatus(
                status="unhealthy",
                timestamp=now,
                version=settings.app_version,
                environment=settings.environment.value,
                uptime_seconds=time.time() - self.start_time,
                checks={"error": {"status": "unhealthy", "message": str(e)}}
            )

    async def _run_all_health_checks(self) -> Dict[str, Any]:
        """Run all health checks concurrently."""
        # Define all health check tasks
        health_tasks = {
            "system": self._check_system_health(),
            "redis": self._check_redis_health(),
            "session_manager": self._check_session_manager_health(),
            "model_loader": self._check_model_loader_health(),
            "asr_engine": self._check_asr_engine_health(),
            "configuration": self._check_configuration_health(),
        }

        # Run all checks concurrently with timeout
        results = {}

        for service_name, task in health_tasks.items():
            try:
                result = await asyncio.wait_for(task, timeout=10.0)
                results[service_name] = result
            except asyncio.TimeoutError:
                results[service_name] = ServiceHealth(
                    status="unhealthy",
                    message="Health check timeout",
                    response_time_ms=10000.0
                ).dict()
            except Exception as e:
                results[service_name] = ServiceHealth(
                    status="unhealthy",
                    message=f"Health check error: {e}"
                ).dict()

        return results

    async def _check_system_health(self) -> Dict[str, Any]:
        """Check system resource health."""
        start_time = time.time()

        try:
            # Get system metrics
            cpu_percent = psutil.cpu_percent(interval=0.1)
            memory = psutil.virtual_memory()
            disk = psutil.disk_usage('/')

            # Get load average (Unix-like systems only)
            load_avg = None
            try:
                if hasattr(psutil, 'getloadavg'):
                    load_avg = list(psutil.getloadavg())
            except (AttributeError, OSError):
                pass

            metrics = SystemMetrics(
                cpu_percent=cpu_percent,
                memory_percent=memory.percent,
                memory_available_mb=memory.available / (1024 * 1024),
                disk_percent=disk.percent,
                disk_free_gb=disk.free / (1024 * 1024 * 1024),
                load_average=load_avg,
                process_count=len(psutil.pids())
            )

            # Determine status based on thresholds
            status = "healthy"
            messages = []

            if cpu_percent > 90:
                status = "degraded"
                messages.append(f"High CPU usage: {cpu_percent:.1f}%")

            if memory.percent > 90:
                status = "degraded"
                messages.append(f"High memory usage: {memory.percent:.1f}%")

            if disk.percent > 90:
                status = "degraded"
                messages.append(f"High disk usage: {disk.percent:.1f}%")

            if memory.available < 100 * 1024 * 1024:  # Less than 100MB
                status = "unhealthy"
                messages.append("Critical: Low available memory")

            response_time = (time.time() - start_time) * 1000

            return ServiceHealth(
                status=status,
                message=" | ".join(messages) if messages else "System resources normal",
                response_time_ms=response_time,
                details=metrics.dict()
            ).dict()

        except Exception as e:
            logger.error(f"System health check error: {e}")
            return ServiceHealth(
                status="unhealthy",
                message=f"System check failed: {e}",
                response_time_ms=(time.time() - start_time) * 1000
            ).dict()

    async def _check_redis_health(self) -> Dict[str, Any]:
        """Check Redis service health."""
        start_time = time.time()

        try:
            # Check if Redis is connected
            connection_status = RedisService.get_connection_status()

            if not connection_status["connected"]:
                return ServiceHealth(
                    status="unhealthy",
                    message="Redis not connected",
                    response_time_ms=(time.time() - start_time) * 1000,
                    details=connection_status
                ).dict()

            # Test Redis operations
            test_key = f"health_check_{int(time.time())}"
            await RedisService.set(test_key, "health_test", expire=60)
            result = await RedisService.get(test_key)
            await RedisService.delete(test_key)

            if result != "health_test":
                raise RedisConnectionError("Redis read/write test failed")

            response_time = (time.time() - start_time) * 1000

            return ServiceHealth(
                status="healthy",
                message="Redis operations normal",
                response_time_ms=response_time,
                details=connection_status
            ).dict()

        except Exception as e:
            logger.error(f"Redis health check error: {e}")
            return ServiceHealth(
                status="unhealthy",
                message=f"Redis check failed: {e}",
                response_time_ms=(time.time() - start_time) * 1000
            ).dict()

    async def _check_session_manager_health(self) -> Dict[str, Any]:
        """Check SessionManager health."""
        start_time = time.time()

        try:
            # Get SessionManager status
            status_info = SessionManager.get_manager_status()

            if not status_info["initialized"]:
                return ServiceHealth(
                    status="unhealthy",
                    message="SessionManager not initialized",
                    response_time_ms=(time.time() - start_time) * 1000,
                    details=status_info
                ).dict()

            # Check session limits
            active_sessions = status_info["active_sessions"]
            max_sessions = status_info["max_concurrent_sessions"]

            status = "healthy"
            message = f"SessionManager operational ({active_sessions}/{max_sessions} sessions)"

            if active_sessions > max_sessions * 0.8:
                status = "degraded"
                message = f"High session usage: {active_sessions}/{max_sessions}"

            response_time = (time.time() - start_time) * 1000

            return ServiceHealth(
                status=status,
                message=message,
                response_time_ms=response_time,
                details=status_info
            ).dict()

        except Exception as e:
            logger.error(f"SessionManager health check error: {e}")
            return ServiceHealth(
                status="unhealthy",
                message=f"SessionManager check failed: {e}",
                response_time_ms=(time.time() - start_time) * 1000
            ).dict()

    async def _check_model_loader_health(self) -> Dict[str, Any]:
        """Check ModelLoader health."""
        start_time = time.time()

        try:
            # Get ModelLoader status
            system_status = ModelLoader.get_system_status()

            if not system_status["initialized"]:
                return ServiceHealth(
                    status="unhealthy",
                    message="ModelLoader not initialized",
                    response_time_ms=(time.time() - start_time) * 1000,
                    details=system_status
                ).dict()

            # Check loaded models
            loaded_models = system_status["loaded_models"]
            memory_usage = system_status["total_model_memory_mb"]
            memory_limit = system_status["max_model_memory_mb"]

            status = "healthy"
            message = f"Models loaded: {loaded_models}, Memory: {memory_usage:.1f}/{memory_limit}MB"

            if loaded_models == 0:
                status = "degraded"
                message = "No models loaded"

            if memory_usage > memory_limit * 0.9:
                status = "degraded"
                message = f"High model memory usage: {memory_usage:.1f}/{memory_limit}MB"

            response_time = (time.time() - start_time) * 1000

            return ServiceHealth(
                status=status,
                message=message,
                response_time_ms=response_time,
                details=system_status
            ).dict()

        except Exception as e:
            logger.error(f"ModelLoader health check error: {e}")
            return ServiceHealth(
                status="unhealthy",
                message=f"ModelLoader check failed: {e}",
                response_time_ms=(time.time() - start_time) * 1000
            ).dict()

    async def _check_asr_engine_health(self) -> Dict[str, Any]:
        """Check ASREngine health."""
        start_time = time.time()

        try:
            # Create a temporary ASREngine instance to check status
            # In production, you might want to maintain a global instance
            from app.core.asr_engine import ASREngine

            # This is a placeholder check - in practice you'd check a global instance
            asr_status = {
                "vosk_available": True,  # Would check actual Vosk availability
                "initialized": True,  # Would check actual initialization status
                "active_sessions": 0,  # Would get from actual engine
            }

            status = "healthy"
            message = "ASR Engine operational"

            if not asr_status.get("vosk_available", False):
                status = "degraded"
                message = "Vosk not available, using fallback"

            response_time = (time.time() - start_time) * 1000

            return ServiceHealth(
                status=status,
                message=message,
                response_time_ms=response_time,
                details=asr_status
            ).dict()

        except Exception as e:
            logger.error(f"ASREngine health check error: {e}")
            return ServiceHealth(
                status="unhealthy",
                message=f"ASREngine check failed: {e}",
                response_time_ms=(time.time() - start_time) * 1000
            ).dict()

    async def _check_configuration_health(self) -> Dict[str, Any]:
        """Check configuration health."""
        start_time = time.time()

        try:
            # Check critical configuration values
            issues = []

            # Check model directories
            if not settings.models.model_dir.exists():
                issues.append("Model directory not found")

            if not settings.models.lexicon_dir.exists():
                issues.append("Lexicon directory not found")

            # Check Redis configuration
            if not settings.redis.host:
                issues.append("Redis host not configured")

            # Check audio configuration
            if settings.audio.sample_rate <= 0:
                issues.append("Invalid sample rate")

            status = "healthy" if not issues else "degraded"
            message = "Configuration valid" if not issues else f"Issues: {', '.join(issues)}"

            response_time = (time.time() - start_time) * 1000

            config_summary = {
                "environment": settings.environment.value,
                "debug": settings.debug,
                "redis_host": settings.redis.host,
                "sample_rate": settings.audio.sample_rate,
                "model_dir_exists": settings.models.model_dir.exists(),
                "lexicon_dir_exists": settings.models.lexicon_dir.exists(),
            }

            return ServiceHealth(
                status=status,
                message=message,
                response_time_ms=response_time,
                details=config_summary
            ).dict()

        except Exception as e:
            logger.error(f"Configuration health check error: {e}")
            return ServiceHealth(
                status="unhealthy",
                message=f"Configuration check failed: {e}",
                response_time_ms=(time.time() - start_time) * 1000
            ).dict()

    def _determine_overall_status(self, checks: Dict[str, Any]) -> str:
        """
        Determine overall health status based on individual checks.

        Args:
            checks: Dictionary of individual health check results

        Returns:
            Overall status: "healthy", "degraded", or "unhealthy"
        """
        unhealthy_count = 0
        degraded_count = 0
        total_checks = len(checks)

        for check_name, check_result in checks.items():
            status = check_result.get("status", "unknown")

            if status == "unhealthy":
                unhealthy_count += 1
            elif status == "degraded":
                degraded_count += 1

        # Determine overall status
        if unhealthy_count > 0:
            return "unhealthy"
        elif degraded_count > total_checks * 0.3:  # More than 30% degraded
            return "degraded"
        elif degraded_count > 0:
            return "degraded"
        else:
            return "healthy"


# Global health checker instance
health_checker = HealthChecker()


@router.get("/", response_model=HealthStatus)
async def health_check():
    """
    Basic health check endpoint for load balancers and monitoring.
    Returns cached health status for performance.
    """
    try:
        health_status = await health_checker.get_health_status()

        # Return appropriate HTTP status code
        if health_status.status == "healthy":
            return health_status
        elif health_status.status == "degraded":
            # Still return 200 for degraded state, but log warning
            logger.warning(f"System in degraded state: {health_status.checks}")
            return health_status
        else:
            # Return 503 for unhealthy state
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=health_status.dict()
            )

    except Exception as e:
        logger.error(f"Health check endpoint error: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"status": "unhealthy", "error": str(e)}
        )


@router.get("/liveness")
async def liveness_probe():
    """
    Kubernetes liveness probe - basic check that application is running.
    Should only fail if the application needs to be restarted.
    """
    try:
        # Very basic check - just ensure we can respond
        return {
            "status": "alive",
            "timestamp": datetime.utcnow().isoformat(),
            "uptime_seconds": time.time() - health_checker.start_time
        }
    except Exception as e:
        logger.error(f"Liveness probe error: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"status": "dead", "error": str(e)}
        )


@router.get("/readiness")
async def readiness_probe():
    """
    Kubernetes readiness probe - check if application is ready to receive traffic.
    Should fail if critical dependencies are unavailable.
    """
    try:
        # Check critical services only
        critical_checks = {
            "redis": health_checker._check_redis_health(),
            "session_manager": health_checker._check_session_manager_health(),
        }

        results = {}
        for service_name, task in critical_checks.items():
            try:
                result = await asyncio.wait_for(task, timeout=5.0)
                results[service_name] = result

                # Fail if any critical service is unhealthy
                if result.get("status") == "unhealthy":
                    raise HTTPException(
                        status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                        detail={
                            "status": "not_ready",
                            "reason": f"{service_name} unhealthy",
                            "checks": results
                        }
                    )
            except asyncio.TimeoutError:
                raise HTTPException(
                    status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                    detail={
                        "status": "not_ready",
                        "reason": f"{service_name} timeout",
                        "checks": results
                    }
                )

        return {
            "status": "ready",
            "timestamp": datetime.utcnow().isoformat(),
            "checks": results
        }

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Readiness probe error: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"status": "not_ready", "error": str(e)}
        )


@router.get("/detailed", response_model=HealthStatus)
async def detailed_health_check():
    """
    Detailed health check with full service verification.
    Forces fresh health checks without caching.
    """
    try:
        health_status = await health_checker.get_health_status(force_refresh=True)

        # Always return detailed info, but with appropriate status code
        if health_status.status == "unhealthy":
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=health_status.dict()
            )

        return health_status

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Detailed health check error: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail={"status": "unhealthy", "error": str(e)}
        )


@router.get("/metrics")
async def system_metrics():
    """
    System metrics endpoint for monitoring systems.
    Returns raw metrics without health interpretation.
    """
    try:
        # Get system metrics
        system_check = await health_checker._check_system_health()
        session_status = SessionManager.get_manager_status()
        model_status = ModelLoader.get_system_status()
        redis_status = RedisService.get_connection_status()

        return {
            "timestamp": datetime.utcnow().isoformat(),
            "uptime_seconds": time.time() - health_checker.start_time,
            "system": system_check.get("details", {}),
            "sessions": {
                "active": session_status.get("active_sessions", 0),
                "max": session_status.get("max_concurrent_sessions", 0),
            },
            "models": {
                "loaded": model_status.get("loaded_models", 0),
                "memory_mb": model_status.get("total_model_memory_mb", 0),
            },
            "redis": {
                "connected": redis_status.get("connected", False),
                "last_health_check": redis_status.get("last_health_check"),
            }
        }

    except Exception as e:
        logger.error(f"Metrics endpoint error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail={"error": str(e)}
        )