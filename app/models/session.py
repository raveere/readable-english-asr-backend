# app/models/session.py
"""
Comprehensive session models for ASR application with validation,
efficient storage, and integration with session management.
"""

import uuid
from datetime import datetime, timedelta
from enum import Enum
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field, field_validator, model_validator, computed_field

from app.config import settings


class RecognitionMode(str, Enum):
    """Recognition modes for ASR processing."""
    DECODE = "decode"
    VOCABULARY = "vocabulary"
    FLUENCY = "fluency"


class SessionState(str, Enum):
    """Session lifecycle states."""
    INITIALIZING = "initializing"
    READY = "ready"
    PROCESSING = "processing"
    PAUSED = "paused"
    COMPLETED = "completed"
    ERROR = "error"
    EXPIRED = "expired"


class ConnectionType(str, Enum):
    """Types of connections for the session."""
    WEBSOCKET = "websocket"
    HTTP = "http"
    API = "api"


class ProcessingStatus(BaseModel):
    """Audio processing status and metrics."""

    processed_chunks: int = Field(default=0, ge=0, description="Number of processed audio chunks")
    total_chunks: int = Field(default=0, ge=0, description="Total number of audio chunks")
    total_audio_duration_ms: int = Field(default=0, ge=0, description="Total audio duration in milliseconds")
    processing_time_ms: int = Field(default=0, ge=0, description="Total processing time in milliseconds")
    average_confidence: float = Field(default=0.0, ge=0.0, le=1.0, description="Average recognition confidence")

    @computed_field
    @property
    def progress_percentage(self) -> float:
        """Calculate processing progress as percentage."""
        if self.total_chunks == 0:
            return 0.0
        return min(100.0, (self.processed_chunks / self.total_chunks) * 100.0)

    @computed_field
    @property
    def total_audio_duration_seconds(self) -> float:
        """Get total audio duration in seconds."""
        return self.total_audio_duration_ms / 1000.0


class RecognitionResult(BaseModel):
    """Individual recognition result."""

    text: str = Field(..., min_length=1, max_length=10000, description="Recognized text")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Recognition confidence score")
    start_time_ms: int = Field(..., ge=0, description="Start time in milliseconds")
    end_time_ms: int = Field(..., ge=0, description="End time in milliseconds")
    chunk_index: int = Field(..., ge=0, description="Audio chunk index")
    is_final: bool = Field(default=False, description="Whether this is a final result")
    alternatives: List[str] = Field(default_factory=list, description="Alternative recognition results")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional metadata")

    @field_validator("end_time_ms")
    @classmethod
    def validate_end_time(cls, v: int, info) -> int:
        """Ensure end time is after start time."""
        if hasattr(info.data, 'start_time_ms') and v < info.data['start_time_ms']:
            raise ValueError("End time must be after start time")
        return v

    @computed_field
    @property
    def duration_ms(self) -> int:
        """Calculate result duration in milliseconds."""
        return self.end_time_ms - self.start_time_ms


class ExpectedContent(BaseModel):
    """Content that the user is expected to read for recognition."""

    mode: RecognitionMode = Field(..., description="Recognition mode")
    items: List[str] = Field(..., min_length=1, max_length=1000, description="Content items to read")
    current_index: int = Field(default=0, ge=0, description="Current item index")
    metadata: Dict[str, Any] = Field(default_factory=dict, description="Additional content metadata")

    @field_validator("items")
    @classmethod
    def validate_items(cls, v: List[str]) -> List[str]:
        """Validate content items based on mode."""
        if not v:
            raise ValueError("Items list cannot be empty")

        # Validate individual items
        for i, item in enumerate(v):
            if not item or not item.strip():
                raise ValueError(f"Item {i} cannot be empty")
            if len(item) > 5000:  # Reasonable limit for individual items
                raise ValueError(f"Item {i} exceeds maximum length")

        return [item.strip() for item in v]

    @field_validator("current_index")
    @classmethod
    def validate_current_index(cls, v: int, info) -> int:
        """Ensure current index is within bounds."""
        if hasattr(info.data, 'items') and info.data['items'] and v >= len(info.data['items']):
            raise ValueError("Current index exceeds items length")
        return v

    @computed_field
    @property
    def current_item(self) -> Optional[str]:
        """Get the current item based on index."""
        if 0 <= self.current_index < len(self.items):
            return self.items[self.current_index]
        return None

    @computed_field
    @property
    def remaining_items(self) -> int:
        """Get number of remaining items."""
        return max(0, len(self.items) - self.current_index - 1)


class ErrorInfo(BaseModel):
    """Session error information."""

    error_code: str = Field(..., min_length=1, max_length=100, description="Error code")
    error_message: str = Field(..., min_length=1, max_length=1000, description="Human-readable error message")
    error_timestamp: datetime = Field(default_factory=datetime.utcnow, description="When the error occurred")
    error_context: Dict[str, Any] = Field(default_factory=dict, description="Additional error context")
    is_recoverable: bool = Field(default=False, description="Whether the error is recoverable")


class ConnectionInfo(BaseModel):
    """Connection-specific information."""

    connection_type: ConnectionType = Field(default=ConnectionType.WEBSOCKET, description="Type of connection")
    connection_id: Optional[str] = Field(default=None, description="Connection identifier")
    client_ip: Optional[str] = Field(default=None, description="Client IP address")
    user_agent: Optional[str] = Field(default=None, max_length=500, description="Client user agent")
    connected_at: datetime = Field(default_factory=datetime.utcnow, description="Connection timestamp")
    last_ping: Optional[datetime] = Field(default=None, description="Last ping/heartbeat timestamp")


class Session(BaseModel):
    """
    Comprehensive ASR session model with validation, efficient storage,
    and integration with session management.
    """

    # Core session identification
    id: str = Field(default_factory=lambda: str(uuid.uuid4()), description="Unique session identifier")
    user_id: Optional[str] = Field(default=None, max_length=100, description="User identifier")

    # Session state and mode
    mode: RecognitionMode = Field(..., description="Recognition mode")
    state: SessionState = Field(default=SessionState.INITIALIZING, description="Current session state")

    # Content and configuration
    expected_content: ExpectedContent = Field(..., description="Content for recognition")

    # Timestamps and lifecycle
    created_at: datetime = Field(default_factory=datetime.utcnow, description="Session creation timestamp")
    updated_at: datetime = Field(default_factory=datetime.utcnow, description="Last update timestamp")
    last_activity: datetime = Field(default_factory=datetime.utcnow, description="Last activity timestamp")
    expires_at: Optional[datetime] = Field(default=None, description="Session expiration timestamp")

    # Connection information
    connection_info: Optional[ConnectionInfo] = Field(default=None, description="Connection details")

    # Processing state and metrics
    processing_status: ProcessingStatus = Field(default_factory=ProcessingStatus, description="Processing status")

    # Recognition results (store references, not full data)
    results: List[RecognitionResult] = Field(default_factory=list, max_length=10000, description="Recognition results")
    current_utterance: Optional[str] = Field(default=None, max_length=5000,
                                             description="Current utterance being processed")

    # Error handling
    error_info: Optional[ErrorInfo] = Field(default=None, description="Error information if session failed")

    # Configuration overrides
    config_overrides: Dict[str, Any] = Field(default_factory=dict,
                                             description="Session-specific configuration overrides")

    # Audio processing metadata (not the actual audio data)
    audio_metadata: Dict[str, Any] = Field(default_factory=dict, description="Audio processing metadata")

    class Config:
        """Pydantic configuration."""
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None,
        }
        validate_assignment = True
        use_enum_values = True

    @field_validator("id")
    @classmethod
    def validate_id(cls, v: str) -> str:
        """Validate session ID format."""
        if not v or len(v) < 10:
            raise ValueError("Session ID must be at least 10 characters")
        return v

    @field_validator("results")
    @classmethod
    def validate_results_size(cls, v: List[RecognitionResult]) -> List[RecognitionResult]:
        """Validate results list size to prevent memory issues."""
        max_results = 10000  # Configurable limit
        if len(v) > max_results:
            raise ValueError(f"Too many results: {len(v)}. Maximum allowed: {max_results}")
        return v

    @model_validator(mode="after")
    def validate_session_consistency(self) -> "Session":
        """Validate session state consistency."""
        # Ensure expires_at is set if not provided
        if self.expires_at is None:
            self.expires_at = self.created_at + timedelta(seconds=settings.ws_connection_timeout)

        # Validate state transitions
        if self.state == SessionState.ERROR and self.error_info is None:
            raise ValueError("Error state requires error_info")

        # Ensure timestamps are consistent
        if self.updated_at < self.created_at:
            self.updated_at = self.created_at

        if self.last_activity < self.created_at:
            self.last_activity = self.created_at

        return self

    def update_activity(self) -> None:
        """Update last activity and updated timestamps."""
        now = datetime.utcnow()
        self.last_activity = now
        self.updated_at = now

    def set_state(self, new_state: SessionState, error_info: Optional[ErrorInfo] = None) -> None:
        """
        Set session state with proper validation.

        Args:
            new_state: New session state
            error_info: Error information if transitioning to error state
        """
        if new_state == SessionState.ERROR and error_info is None:
            raise ValueError("Error state requires error information")

        self.state = new_state
        if error_info:
            self.error_info = error_info

        self.update_activity()

    def add_result(self, result: RecognitionResult) -> None:
        """
        Add a recognition result with proper handling for different modes.

        Args:
            result: Recognition result to add
        """
        # Limit results to prevent memory issues
        max_results = 10000
        if len(self.results) >= max_results:
            self.results = self.results[-(max_results - 1):]

        if self.mode == RecognitionMode.DECODE:
            # In decode mode, replace partial results, keep only final results
            if result.is_final:
                # Remove any partial results for current utterance
                self.results = [r for r in self.results if r.is_final]
                # Add the final result
                self.results.append(result)
            else:
                # Replace any existing partial results
                self.results = [r for r in self.results if r.is_final]
                self.results.append(result)
        else:
            # For other modes, keep all results
            self.results.append(result)

        self.update_activity()

        # Update processing status
        if result.is_final:
            self.processing_status.processed_chunks += 1

        # Update average confidence
        final_results = [r for r in self.results if r.is_final]
        if final_results:
            total_confidence = sum(r.confidence for r in final_results)
            self.processing_status.average_confidence = total_confidence / len(final_results)

    def advance_content(self) -> bool:
        """
        Advance to the next content item.

        Returns:
            True if advanced, False if at end
        """
        if self.expected_content.current_index < len(self.expected_content.items) - 1:
            self.expected_content.current_index += 1
            self.update_activity()
            return True
        return False

    def is_expired(self) -> bool:
        """Check if session has expired."""
        if self.expires_at is None:
            return False
        return datetime.utcnow() > self.expires_at

    def extend_expiration(self, additional_seconds: int = None) -> None:
        """
        Extend session expiration.

        Args:
            additional_seconds: Additional seconds to extend, or None for default
        """
        if additional_seconds is None:
            additional_seconds = settings.ws_connection_timeout

        if self.expires_at:
            self.expires_at += timedelta(seconds=additional_seconds)
        else:
            self.expires_at = datetime.utcnow() + timedelta(seconds=additional_seconds)

        self.update_activity()

    @computed_field
    @property
    def duration_seconds(self) -> float:
        """Calculate session duration in seconds."""
        return (self.last_activity - self.created_at).total_seconds()

    @computed_field
    @property
    def time_until_expiry_seconds(self) -> Optional[float]:
        """Calculate seconds until expiration."""
        if self.expires_at is None:
            return None

        remaining = self.expires_at - datetime.utcnow()
        return max(0.0, remaining.total_seconds())

    @computed_field
    @property
    def progress_percentage(self) -> float:
        """Calculate overall session progress."""
        if not self.expected_content.items:
            return 0.0

        completed_items = self.expected_content.current_index
        total_items = len(self.expected_content.items)

        return min(100.0, (completed_items / total_items) * 100.0)

    def to_summary_dict(self) -> Dict[str, Any]:
        """
        Create a summary dictionary for efficient storage/transmission.

        Returns:
            Lightweight summary of session
        """
        return {
            "id": self.id,
            "user_id": self.user_id,
            "mode": self.mode.value,
            "state": self.state.value,
            "created_at": self.created_at.isoformat(),
            "last_activity": self.last_activity.isoformat(),
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "progress_percentage": self.progress_percentage,
            "results_count": len(self.results),
            "current_item_index": self.expected_content.current_index,
            "total_items": len(self.expected_content.items),
            "error": self.error_info.error_code if self.error_info else None,
        }


# Utility functions for session management
def create_session(
        mode: RecognitionMode,
        content_items: List[str],
        user_id: Optional[str] = None,
        connection_info: Optional[ConnectionInfo] = None,
        **kwargs
) -> Session:
    """
    Create a new session with validation.

    Args:
        mode: Recognition mode
        content_items: List of content items for recognition
        user_id: Optional user identifier
        connection_info: Optional connection information
        **kwargs: Additional session parameters

    Returns:
        Created session
    """
    expected_content = ExpectedContent(mode=mode, items=content_items)

    return Session(
        mode=mode,
        expected_content=expected_content,
        user_id=user_id,
        connection_info=connection_info,
        **kwargs
    )