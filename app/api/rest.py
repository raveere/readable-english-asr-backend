# app/api/rest.py
"""
Comprehensive REST API for ASR functionality with session management,
audio processing, and integration with all refactored services.
"""

import asyncio
import tempfile
import time
from io import BytesIO
from pathlib import Path
from typing import Any, Dict, List, Optional, Union

import numpy as np
from fastapi import (
    APIRouter,
    Depends,
    File,
    Form,
    HTTPException,
    Query,
    UploadFile,
    status
)
from fastapi.responses import JSONResponse
from pydantic import BaseModel, Field, field_validator

from app.config import settings
from app.core.asr_engine import ASREngine, ASRError
from app.models.session import (
    Session,
    RecognitionMode,
    SessionState,
    create_session,
    ConnectionInfo,
    ConnectionType
)
from app.services.session_manager import (
    SessionManager,
    SessionError,
    SessionNotFoundError,
    SessionLimitExceededError
)
from app.utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter()


# Request/Response Models
class SessionCreateRequest(BaseModel):
    """Request model for creating a new session."""
    mode: RecognitionMode
    expected_content: List[str] = Field(..., min_length=1, max_length=1000)
    user_id: Optional[str] = Field(None, max_length=100)
    metadata: Dict[str, Any] = Field(default_factory=dict)

    @field_validator("expected_content")
    @classmethod
    def validate_content(cls, v: List[str]) -> List[str]:
        """Validate expected content."""
        if not v:
            raise ValueError("Expected content cannot be empty")

        for item in v:
            if not item.strip():
                raise ValueError("Content items cannot be empty")
            if len(item) > 5000:
                raise ValueError("Content item too long")

        return [item.strip() for item in v]


class SessionResponse(BaseModel):
    """Response model for session operations."""
    id: str
    mode: str
    state: str
    created_at: str
    last_activity: str
    expires_at: Optional[str]
    progress_percentage: float
    expected_content_count: int
    current_item_index: int
    results_count: int
    error: Optional[str] = None


class AudioProcessRequest(BaseModel):
    """Request model for audio processing."""
    session_id: str
    audio_format: str = Field(default="wav", pattern="^(wav|mp3|flac|ogg)$")
    sample_rate: int = Field(default=16000, gt=0, le=48000)
    is_final: bool = Field(default=False)


class ProcessingResult(BaseModel):
    """Response model for processing results."""
    text: str
    confidence: float
    is_final: bool
    timestamp: float
    chunk_index: Optional[int] = None
    word_timings: List[Dict[str, Any]] = Field(default_factory=list)
    session_progress: float


class BatchProcessRequest(BaseModel):
    """Request model for batch audio processing."""
    mode: RecognitionMode
    expected_content: List[str]
    audio_format: str = Field(default="wav")
    user_id: Optional[str] = None


class BatchProcessResponse(BaseModel):
    """Response model for batch processing."""
    session_id: str
    results: List[ProcessingResult]
    overall_confidence: float
    processing_time_seconds: float
    session_summary: SessionResponse


class ErrorResponse(BaseModel):
    """Error response model."""
    error: str
    message: str
    details: Optional[Dict[str, Any]] = None
    timestamp: float


# Dependency injection
async def get_asr_engine() -> ASREngine:
    """Get ASR engine instance."""
    # In a real application, you might maintain a global instance
    # For now, we'll create a temporary one
    engine = ASREngine()
    if not engine._initialized:
        await engine.initialize()
    return engine


async def validate_session_access(session_id: str) -> Session:
    """
    Validate session exists and return it.

    Args:
        session_id: Session identifier

    Returns:
        Session object

    Raises:
        HTTPException: If session not found or invalid
    """
    try:
        session = await SessionManager.get_session(session_id)
        return session
    except SessionNotFoundError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=ErrorResponse(
                error="session_not_found",
                message=f"Session {session_id} not found",
                timestamp=time.time()
            ).dict()
        )
    except Exception as e:
        logger.error(f"Error validating session {session_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=ErrorResponse(
                error="session_error",
                message=str(e),
                timestamp=time.time()
            ).dict()
        )


def session_to_response(session: Session) -> SessionResponse:
    """Convert Session model to SessionResponse."""
    return SessionResponse(
        id=session.id,
        mode=session.mode.value,
        state=session.state.value,
        created_at=session.created_at.isoformat(),
        last_activity=session.last_activity.isoformat(),
        expires_at=session.expires_at.isoformat() if session.expires_at else None,
        progress_percentage=session.progress_percentage,
        expected_content_count=len(session.expected_content.items),
        current_item_index=session.expected_content.current_index,
        results_count=len(session.results),
        error=session.error_info.error_code if session.error_info else None
    )


# API Endpoints
@router.get("/status")
async def get_api_status():
    """Get API status and service health."""
    try:
        # Get service status information
        session_status = SessionManager.get_manager_status()

        return {
            "status": "ready",
            "timestamp": time.time(),
            "version": settings.app_version,
            "environment": settings.environment.value,
            "services": {
                "session_manager": {
                    "initialized": session_status["initialized"],
                    "active_sessions": session_status["active_sessions"],
                    "max_sessions": session_status["max_concurrent_sessions"]
                },
                "supported_audio_formats": settings.audio.supported_formats,
                "max_audio_duration": settings.audio.max_audio_duration,
                "sample_rate": settings.audio.sample_rate
            }
        }
    except Exception as e:
        logger.error(f"Status endpoint error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=ErrorResponse(
                error="status_error",
                message=str(e),
                timestamp=time.time()
            ).dict()
        )


@router.post("/sessions", response_model=SessionResponse, status_code=status.HTTP_201_CREATED)
async def create_session_endpoint(request: SessionCreateRequest):
    """Create a new ASR session."""
    try:
        # Create connection info for REST API
        connection_info = ConnectionInfo(
            connection_type=ConnectionType.HTTP,
            connection_id=f"rest_{int(time.time())}",
            user_agent="REST-API"
        )

        # Create session
        session = create_session(
            mode=request.mode,
            content_items=request.expected_content,
            user_id=request.user_id,
            connection_info=connection_info
        )

        # Add metadata if provided
        if request.metadata:
            session.config_overrides.update(request.metadata)

        # Store session
        created_session = await SessionManager.create_session(session)

        logger.info(f"Created REST session: {created_session.id}")

        return session_to_response(created_session)

    except SessionLimitExceededError as e:
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail=ErrorResponse(
                error="session_limit_exceeded",
                message=str(e),
                timestamp=time.time()
            ).dict()
        )
    except Exception as e:
        logger.error(f"Session creation error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=ErrorResponse(
                error="session_creation_failed",
                message=str(e),
                timestamp=time.time()
            ).dict()
        )


@router.get("/sessions/{session_id}", response_model=SessionResponse)
async def get_session_endpoint(session: Session = Depends(validate_session_access)):
    """Get session information."""
    return session_to_response(session)


@router.put("/sessions/{session_id}", response_model=SessionResponse)
async def update_session_endpoint(
        session_id: str,
        updates: Dict[str, Any],
        session: Session = Depends(validate_session_access)
):
    """Update session configuration."""
    try:
        # Apply allowed updates
        if "metadata" in updates:
            session.config_overrides.update(updates["metadata"])

        if "current_index" in updates:
            new_index = updates["current_index"]
            if 0 <= new_index < len(session.expected_content.items):
                session.expected_content.current_index = new_index

        # Update session
        updated_session = await SessionManager.update_session(session)

        logger.info(f"Updated REST session: {session_id}")

        return session_to_response(updated_session)

    except Exception as e:
        logger.error(f"Session update error for {session_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=ErrorResponse(
                error="session_update_failed",
                message=str(e),
                timestamp=time.time()
            ).dict()
        )


@router.delete("/sessions/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session_endpoint(session: Session = Depends(validate_session_access)):
    """Delete a session."""
    try:
        await SessionManager.cleanup_session(session.id)
        logger.info(f"Deleted REST session: {session.id}")
    except Exception as e:
        logger.error(f"Session deletion error for {session.id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=ErrorResponse(
                error="session_deletion_failed",
                message=str(e),
                timestamp=time.time()
            ).dict()
        )


@router.get("/sessions")
async def list_sessions(
        limit: int = Query(10, ge=1, le=100),
        offset: int = Query(0, ge=0)
):
    """List active sessions (for admin/monitoring purposes)."""
    try:
        active_session_ids = await SessionManager.get_active_sessions()

        # Simple pagination
        paginated_ids = active_session_ids[offset:offset + limit]

        return {
            "sessions": paginated_ids,
            "total": len(active_session_ids),
            "limit": limit,
            "offset": offset
        }

    except Exception as e:
        logger.error(f"Session listing error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=ErrorResponse(
                error="session_listing_failed",
                message=str(e),
                timestamp=time.time()
            ).dict()
        )


@router.post("/sessions/{session_id}/process", response_model=ProcessingResult)
async def process_audio_endpoint(
        session_id: str,
        audio_file: UploadFile = File(...),
        is_final: bool = Form(False),
        session: Session = Depends(validate_session_access),
        asr_engine: ASREngine = Depends(get_asr_engine)
):
    """Process uploaded audio file."""
    try:
        # Validate audio file
        if not audio_file.filename:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No audio file provided"
            )

        # Check file size
        file_size = 0
        audio_content = await audio_file.read()
        file_size = len(audio_content)

        if file_size > settings.audio.max_file_size_mb * 1024 * 1024:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File too large. Max size: {settings.audio.max_file_size_mb}MB"
            )

        # Validate file format
        file_extension = Path(audio_file.filename).suffix.lower().lstrip('.')
        if file_extension not in settings.audio.supported_formats:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Unsupported format. Supported: {settings.audio.supported_formats}"
            )

        # Convert audio to numpy array (simplified - in practice you'd use proper audio libraries)
        audio_array = await _convert_audio_to_numpy(audio_content, file_extension)

        # Process with ASR engine
        result = await asr_engine.process_audio(session, audio_array)

        if not result:
            return ProcessingResult(
                text="",
                confidence=0.0,
                is_final=is_final,
                timestamp=time.time(),
                session_progress=session.progress_percentage
            )

        # Convert result
        processing_result = ProcessingResult(
            text=result.text,
            confidence=result.confidence,
            is_final=result.is_final,
            timestamp=time.time(),
            word_timings=result.word_timings,
            session_progress=session.progress_percentage
        )

        # Update session if final
        if is_final:
            session.advance_content()
            await SessionManager.update_session(session)

        logger.info(f"Processed audio for session {session_id}: {result.text[:50]}...")

        return processing_result

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Audio processing error for session {session_id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=ErrorResponse(
                error="audio_processing_failed",
                message=str(e),
                timestamp=time.time()
            ).dict()
        )


@router.post("/process-batch", response_model=BatchProcessResponse)
async def batch_process_endpoint(
        audio_file: UploadFile = File(...),
        request_data: str = Form(...),  # JSON string of BatchProcessRequest
        asr_engine: ASREngine = Depends(get_asr_engine)
):
    """Process audio file in batch mode (creates session, processes, returns results)."""
    try:
        import json

        # Parse request data
        request = BatchProcessRequest(**json.loads(request_data))

        # Validate audio file
        if not audio_file.filename:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No audio file provided"
            )

        audio_content = await audio_file.read()
        file_size = len(audio_content)

        if file_size > settings.audio.max_file_size_mb * 1024 * 1024:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File too large. Max size: {settings.audio.max_file_size_mb}MB"
            )

        start_time = time.time()

        # Create temporary session
        connection_info = ConnectionInfo(
            connection_type=ConnectionType.API,
            connection_id=f"batch_{int(time.time())}",
            user_agent="REST-API-Batch"
        )

        session = create_session(
            mode=request.mode,
            content_items=request.expected_content,
            user_id=request.user_id,
            connection_info=connection_info
        )

        created_session = await SessionManager.create_session(session)

        try:
            # Convert and process audio
            audio_array = await _convert_audio_to_numpy(audio_content, request.audio_format)

            # Process audio in chunks
            results = []
            chunk_size = settings.audio.sample_rate * 2  # 2 second chunks

            for i in range(0, len(audio_array), chunk_size):
                chunk = audio_array[i:i + chunk_size]
                is_final = (i + chunk_size) >= len(audio_array)

                result = await asr_engine.process_audio(created_session, chunk)

                if result and result.text.strip():
                    processing_result = ProcessingResult(
                        text=result.text,
                        confidence=result.confidence,
                        is_final=is_final,
                        timestamp=time.time(),
                        chunk_index=i // chunk_size,
                        word_timings=result.word_timings,
                        session_progress=created_session.progress_percentage
                    )
                    results.append(processing_result)

            # Calculate overall confidence
            overall_confidence = sum(r.confidence for r in results) / len(results) if results else 0.0

            processing_time = time.time() - start_time

            # Get final session state
            final_session = await SessionManager.get_session(created_session.id)

            return BatchProcessResponse(
                session_id=created_session.id,
                results=results,
                overall_confidence=overall_confidence,
                processing_time_seconds=processing_time,
                session_summary=session_to_response(final_session)
            )

        finally:
            # Clean up session
            await SessionManager.cleanup_session(created_session.id)

    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Batch processing error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=ErrorResponse(
                error="batch_processing_failed",
                message=str(e),
                timestamp=time.time()
            ).dict()
        )


@router.get("/sessions/{session_id}/results")
async def get_session_results(
        session: Session = Depends(validate_session_access),
        limit: int = Query(100, ge=1, le=1000),
        offset: int = Query(0, ge=0)
):
    """Get recognition results for a session."""
    try:
        # Paginate results
        results = session.results[offset:offset + limit]

        return {
            "session_id": session.id,
            "results": [
                {
                    "text": result.text,
                    "confidence": result.confidence,
                    "start_time_ms": result.start_time_ms,
                    "end_time_ms": result.end_time_ms,
                    "is_final": result.is_final,
                    "chunk_index": result.chunk_index
                }
                for result in results
            ],
            "total_results": len(session.results),
            "limit": limit,
            "offset": offset,
            "session_progress": session.progress_percentage
        }

    except Exception as e:
        logger.error(f"Error getting results for session {session.id}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=ErrorResponse(
                error="results_retrieval_failed",
                message=str(e),
                timestamp=time.time()
            ).dict()
        )


# Helper Functions
async def _convert_audio_to_numpy(audio_content: bytes, file_format: str) -> np.ndarray:
    """
    Convert audio file content to numpy array.

    This is a simplified implementation. In production, you'd use proper
    audio libraries like librosa, pydub, or soundfile.
    """
    try:
        if file_format == "wav":
            # Very basic WAV processing (assumes 16-bit PCM)
            # Skip WAV header (44 bytes) and convert to numpy
            audio_data = audio_content[44:]  # Skip header
            audio_array = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0
            return audio_array
        else:
            # For other formats, you'd use appropriate libraries
            # For now, return a placeholder
            logger.warning(f"Audio format {file_format} not fully implemented")
            return np.array([0.0] * 16000)  # 1 second of silence

    except Exception as e:
        logger.error(f"Audio conversion error: {e}")
        raise ValueError(f"Failed to convert {file_format} audio: {e}")