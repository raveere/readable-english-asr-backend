# app/api/websocket.py
"""
Production-ready WebSocket handler for real-time ASR with comprehensive
error handling, session management, and audio processing.
"""

import asyncio
import json
import time
from typing import Any, Dict, Optional, Union
import numpy as np

from fastapi import WebSocket, WebSocketDisconnect, WebSocketException
from pydantic import BaseModel, ValidationError

from app.config import settings
from app.core.asr_engine import ASREngine
from app.models.session import (
    Session,
    RecognitionMode,
    SessionState,
    ExpectedContent,
    RecognitionResult,
    ErrorInfo,
    ConnectionInfo,
    ConnectionType,
    create_session
)
from app.services.session_manager import SessionManager, SessionError, SessionNotFoundError
from app.services.redis_service import RedisService
from app.ml_models.model_loader import ModelLoader
from app.utils.logger import get_logger

logger = get_logger(__name__)


class WebSocketError(Exception):
    """WebSocket-specific errors."""
    pass


class AudioProcessingError(WebSocketError):
    """Audio processing errors."""
    pass


class SessionConfigurationMessage(BaseModel):
    """Initial session configuration message."""
    mode: RecognitionMode
    expected_content: list[str]
    user_id: Optional[str] = None
    metadata: Dict[str, Any] = {}


class ControlMessage(BaseModel):
    """Control message from client."""
    type: str
    data: Dict[str, Any] = {}


class WebSocketProtocol:
    """WebSocket message protocol constants."""

    # Incoming message types
    CONFIGURE_SESSION = "configure_session"
    END_UTTERANCE = "end_utterance"
    PAUSE_PROCESSING = "pause_processing"
    RESUME_PROCESSING = "resume_processing"
    HEARTBEAT = "heartbeat"

    # Outgoing message types
    SESSION_CREATED = "session_created"
    SESSION_ERROR = "session_error"
    PARTIAL_RESULT = "partial_result"
    FINAL_RESULT = "final_result"
    PROCESSING_STATUS = "processing_status"
    HEARTBEAT_ACK = "heartbeat_ack"


class WebSocketManager:
    """
    Production-ready WebSocket manager with comprehensive session handling,
    audio processing, and error management.
    """

    def __init__(self):
        self.active_connections: Dict[str, WebSocket] = {}
        self.connection_sessions: Dict[str, str] = {}  # websocket_id -> session_id
        self.asr_engine: Optional[ASREngine] = None
        self.heartbeat_tasks: Dict[str, asyncio.Task] = {}

    async def initialize(self) -> None:
        """Initialize the WebSocket manager."""
        try:
            # Initialize ASR engine with loaded models
            self.asr_engine = ASREngine()
            await self.asr_engine.initialize()
            logger.info("WebSocket manager initialized successfully")
        except Exception as e:
            logger.error(f"Failed to initialize WebSocket manager: {e}")
            raise WebSocketError(f"Initialization failed: {e}")

    async def handle_connection(self, websocket: WebSocket) -> None:
        """
        Handle a new WebSocket connection with comprehensive error handling.

        Args:
            websocket: WebSocket connection instance
        """
        connection_id = self._generate_connection_id(websocket)
        session_id: Optional[str] = None

        try:
            # Connection already accepted by FastAPI
            self.active_connections[connection_id] = websocket

            # Get client information
            connection_info = self._create_connection_info(websocket)
            logger.info(f"WebSocket connection accepted: {connection_id} from {connection_info.client_ip}")

            # Start heartbeat monitoring
            self._start_heartbeat_monitoring(connection_id, websocket)

            # Wait for session configuration
            session_id = await self._handle_session_configuration(websocket, connection_info)
            if session_id:
                self.connection_sessions[connection_id] = session_id

            # Main message processing loop
            await self._message_processing_loop(websocket, session_id)

        except WebSocketDisconnect:
            logger.info(f"WebSocket disconnected: {connection_id}")
        except WebSocketException as e:
            logger.error(f"WebSocket error for {connection_id}: {e}")
            await self._send_error_message(websocket, "websocket_error", str(e))
        except Exception as e:
            logger.error(f"Unexpected error in WebSocket handler for {connection_id}: {e}")
            await self._send_error_message(websocket, "internal_error", "Internal server error")
        finally:
            await self._cleanup_connection(connection_id, session_id)

    def _generate_connection_id(self, websocket: WebSocket) -> str:
        """Generate unique connection ID."""
        client_info = f"{websocket.client.host}:{websocket.client.port}" if websocket.client else "unknown"
        timestamp = int(time.time() * 1000)
        return f"ws_{timestamp}_{hash(client_info) % 10000:04d}"

    def _create_connection_info(self, websocket: WebSocket) -> ConnectionInfo:
        """Create connection information from WebSocket."""
        client_ip = websocket.client.host if websocket.client else None
        user_agent = websocket.headers.get("user-agent")

        return ConnectionInfo(
            connection_type=ConnectionType.WEBSOCKET,
            connection_id=self._generate_connection_id(websocket),
            client_ip=client_ip,
            user_agent=user_agent
        )

    def _start_heartbeat_monitoring(self, connection_id: str, websocket: WebSocket) -> None:
        """Start heartbeat monitoring for connection."""

        async def heartbeat_monitor():
            try:
                while connection_id in self.active_connections:
                    await asyncio.sleep(settings.ws_heartbeat_interval)
                    await websocket.send_json({
                        "type": WebSocketProtocol.HEARTBEAT_ACK,
                        "timestamp": time.time()
                    })
            except Exception as e:
                logger.debug(f"Heartbeat monitoring ended for {connection_id}: {e}")

        task = asyncio.create_task(heartbeat_monitor())
        self.heartbeat_tasks[connection_id] = task

    async def _handle_session_configuration(
            self,
            websocket: WebSocket,
            connection_info: ConnectionInfo
    ) -> Optional[str]:
        """
        Handle initial session configuration.

        Returns:
            Session ID if successfully configured
        """
        try:
            # Wait for configuration message with timeout
            config_data = await asyncio.wait_for(
                websocket.receive_text(),
                timeout=30.0  # 30 second timeout for configuration
            )

            # Parse and validate configuration
            config = json.loads(config_data)
            session_config = SessionConfigurationMessage(**config)

            # Create session through SessionManager
            session = create_session(
                mode=session_config.mode,
                content_items=session_config.expected_content,
                user_id=session_config.user_id,
                connection_info=connection_info
            )

            # Store session in SessionManager
            created_session = await SessionManager.create_session(session)

            # Send confirmation
            await websocket.send_json({
                "type": WebSocketProtocol.SESSION_CREATED,
                "session_id": created_session.id,
                "mode": created_session.mode,  # Remove .value since it's already a string
                "status": "ready",
                "expected_content_count": len(created_session.expected_content.items),
                "config": {
                    "sample_rate": settings.audio.sample_rate,
                    "chunk_duration_ms": settings.audio.chunk_duration_ms,
                    "max_audio_duration": settings.audio.max_audio_duration
                }
            })

            logger.info(f"Session configured: {created_session.id} in {created_session.mode} mode")
            return created_session.id

        except asyncio.TimeoutError:
            await self._send_error_message(websocket, "configuration_timeout", "Configuration timeout")
            return None
        except ValidationError as e:
            await self._send_error_message(websocket, "invalid_configuration", str(e))
            return None
        except SessionError as e:
            await self._send_error_message(websocket, "session_error", str(e))
            return None
        except Exception as e:
            logger.error(f"Configuration error: {e}")
            await self._send_error_message(websocket, "configuration_error", str(e))
            return None

    async def _message_processing_loop(self, websocket: WebSocket, session_id: str) -> None:
        """
        Main message processing loop for the WebSocket connection.

        Args:
            websocket: WebSocket connection
            session_id: Session identifier
        """
        if not session_id:
            return

        try:
            while True:
                # Receive message with timeout
                message = await asyncio.wait_for(
                    websocket.receive(),
                    timeout=settings.ws_connection_timeout
                )

                # Process message based on type
                if 'text' in message:
                    await self._handle_text_message(websocket, session_id, message['text'])
                elif 'bytes' in message:
                    await self._handle_audio_message(websocket, session_id, message['bytes'])
                else:
                    logger.warning(f"Unknown message type received for session {session_id}")

        except asyncio.TimeoutError:
            logger.info(f"Connection timeout for session {session_id}")
            await self._send_error_message(websocket, "timeout", "Connection timeout")
        except WebSocketDisconnect:
            raise  # Re-raise to be handled by caller
        except Exception as e:
            logger.error(f"Error in message processing loop for session {session_id}: {e}")
            await self._send_error_message(websocket, "processing_error", str(e))

    async def _handle_text_message(self, websocket: WebSocket, session_id: str, text_data: str) -> None:
        """Handle text-based control messages."""
        try:
            control_data = json.loads(text_data)
            control_msg = ControlMessage(**control_data)

            if control_msg.type == WebSocketProtocol.END_UTTERANCE:
                await self._handle_end_utterance(websocket, session_id)
            elif control_msg.type == WebSocketProtocol.PAUSE_PROCESSING:
                await self._handle_pause_processing(websocket, session_id)
            elif control_msg.type == WebSocketProtocol.RESUME_PROCESSING:
                await self._handle_resume_processing(websocket, session_id)
            elif control_msg.type == WebSocketProtocol.HEARTBEAT:
                await self._handle_heartbeat(websocket, control_msg.data)
            else:
                logger.warning(f"Unknown control message type: {control_msg.type}")

        except (json.JSONDecodeError, ValidationError) as e:
            await self._send_error_message(websocket, "invalid_message", f"Invalid control message: {e}")
        except Exception as e:
            logger.error(f"Error handling text message for session {session_id}: {e}")
            await self._send_error_message(websocket, "message_error", str(e))

    async def _handle_audio_message(self, websocket: WebSocket, session_id: str, audio_data: bytes) -> None:
        """Handle incoming audio data."""
        try:
            # Get session
            session = await SessionManager.get_session(session_id)

            # Validate audio data size
            if len(audio_data) > settings.ws_max_message_size:
                raise AudioProcessingError(f"Audio chunk too large: {len(audio_data)} bytes")

            # Update audio metadata
            session.audio_metadata["last_chunk_size"] = len(audio_data)
            session.audio_metadata["total_bytes_received"] = session.audio_metadata.get("total_bytes_received",
                                                                                        0) + len(audio_data)

            # Process audio chunk
            await self._process_audio_chunk(websocket, session, audio_data)

            # Update session
            await SessionManager.update_session(session)

        except SessionNotFoundError:
            await self._send_error_message(websocket, "session_not_found", f"Session not found: {session_id}")
        except AudioProcessingError as e:
            await self._send_error_message(websocket, "audio_error", str(e))
        except Exception as e:
            logger.error(f"Error handling audio message for session {session_id}: {e}")
            await self._send_error_message(websocket, "audio_processing_error", str(e))

    async def _process_audio_chunk(self, websocket: WebSocket, session: Session, audio_data: bytes) -> None:
        """Process a chunk of audio data."""
        try:
            # Convert audio bytes to numpy array
            audio_array = np.frombuffer(audio_data, dtype=np.int16).astype(np.float32) / 32768.0

            # Validate audio array
            if len(audio_array) == 0:
                return

            # Set session to processing state
            if session.state == SessionState.READY:
                session.set_state(SessionState.PROCESSING)

            # Process with ASR engine
            if self.asr_engine:
                result = await self.asr_engine.process_audio(session, audio_array)

                if result and result.text.strip():
                    # Create recognition result
                    recognition_result = RecognitionResult(
                        text=result.text,
                        confidence=getattr(result, 'confidence', 0.8),
                        start_time_ms=session.processing_status.total_audio_duration_ms,
                        end_time_ms=session.processing_status.total_audio_duration_ms + len(
                            audio_array) * 1000 // settings.audio.sample_rate,
                        chunk_index=session.processing_status.processed_chunks,
                        is_final=getattr(result, 'is_final', False)
                    )

                    # Add to session
                    session.add_result(recognition_result)

                    # Send result to client
                    message_type = WebSocketProtocol.FINAL_RESULT if recognition_result.is_final else WebSocketProtocol.PARTIAL_RESULT
                    await websocket.send_json({
                        "type": message_type,
                        "result": {
                            "text": recognition_result.text,
                            "confidence": recognition_result.confidence,
                            "is_final": recognition_result.is_final,
                            "chunk_index": recognition_result.chunk_index
                        },
                        "session_progress": session.progress_percentage
                    })

                    logger.debug(f"ASR result for session {session.id}: {recognition_result.text[:50]}...")

            # Update processing status
            chunk_duration_ms = len(audio_array) * 1000 // settings.audio.sample_rate
            session.processing_status.total_audio_duration_ms += chunk_duration_ms
            session.processing_status.processed_chunks += 1

        except Exception as e:
            logger.error(f"Error processing audio chunk for session {session.id}: {e}")
            raise AudioProcessingError(f"Audio processing failed: {e}")

    async def _handle_end_utterance(self, websocket: WebSocket, session_id: str) -> None:
        """Handle end of utterance signal."""
        try:
            session = await SessionManager.get_session(session_id)

            # Finalize any pending recognition
            if self.asr_engine:
                final_result = await self.asr_engine.finalize_utterance(session)

                if final_result and final_result.text.strip():
                    recognition_result = RecognitionResult(
                        text=final_result.text,
                        confidence=getattr(final_result, 'confidence', 0.8),
                        start_time_ms=0,  # Will be updated by session
                        end_time_ms=session.processing_status.total_audio_duration_ms,
                        chunk_index=session.processing_status.processed_chunks,
                        is_final=True
                    )

                    session.add_result(recognition_result)

                    await websocket.send_json({
                        "type": WebSocketProtocol.FINAL_RESULT,
                        "result": {
                            "text": recognition_result.text,
                            "confidence": recognition_result.confidence,
                            "is_final": True
                        },
                        "session_progress": session.progress_percentage
                    })

            # Advance to next content item if available
            if session.advance_content():
                await websocket.send_json({
                    "type": WebSocketProtocol.PROCESSING_STATUS,
                    "status": "next_item",
                    "current_item": session.expected_content.current_item,
                    "progress": session.progress_percentage
                })
            else:
                # Session completed
                session.set_state(SessionState.COMPLETED)
                await websocket.send_json({
                    "type": WebSocketProtocol.PROCESSING_STATUS,
                    "status": "completed",
                    "progress": 100.0
                })

            await SessionManager.update_session(session)

        except Exception as e:
            logger.error(f"Error handling end utterance for session {session_id}: {e}")
            await self._send_error_message(websocket, "end_utterance_error", str(e))

    async def _handle_pause_processing(self, websocket: WebSocket, session_id: str) -> None:
        """Handle pause processing request."""
        try:
            session = await SessionManager.get_session(session_id)
            session.set_state(SessionState.PAUSED)
            await SessionManager.update_session(session)

            await websocket.send_json({
                "type": WebSocketProtocol.PROCESSING_STATUS,
                "status": "paused"
            })

        except Exception as e:
            logger.error(f"Error pausing session {session_id}: {e}")

    async def _handle_resume_processing(self, websocket: WebSocket, session_id: str) -> None:
        """Handle resume processing request."""
        try:
            session = await SessionManager.get_session(session_id)
            session.set_state(SessionState.PROCESSING)
            await SessionManager.update_session(session)

            await websocket.send_json({
                "type": WebSocketProtocol.PROCESSING_STATUS,
                "status": "resumed"
            })

        except Exception as e:
            logger.error(f"Error resuming session {session_id}: {e}")

    async def _handle_heartbeat(self, websocket: WebSocket, data: Dict[str, Any]) -> None:
        """Handle heartbeat message."""
        await websocket.send_json({
            "type": WebSocketProtocol.HEARTBEAT_ACK,
            "timestamp": time.time(),
            "client_timestamp": data.get("timestamp")
        })

    async def _send_error_message(self, websocket: WebSocket, error_code: str, error_message: str) -> None:
        """Send error message to client."""
        try:
            await websocket.send_json({
                "type": WebSocketProtocol.SESSION_ERROR,
                "error": {
                    "code": error_code,
                    "message": error_message,
                    "timestamp": time.time()
                }
            })
        except Exception as e:
            logger.error(f"Failed to send error message: {e}")

    async def _cleanup_connection(self, connection_id: str, session_id: Optional[str]) -> None:
        """Clean up connection resources."""
        try:
            # Stop heartbeat monitoring
            if connection_id in self.heartbeat_tasks:
                task = self.heartbeat_tasks[connection_id]
                if not task.done():
                    task.cancel()
                    try:
                        await task
                    except asyncio.CancelledError:
                        pass
                del self.heartbeat_tasks[connection_id]

            # Remove from active connections
            self.active_connections.pop(connection_id, None)
            self.connection_sessions.pop(connection_id, None)

            # Clean up session
            if session_id:
                try:
                    # Clean up ASR engine resources
                    if self.asr_engine:
                        await self.asr_engine.cleanup_session(session_id)

                    # Clean up session
                    await SessionManager.cleanup_session(session_id)

                except Exception as e:
                    logger.error(f"Error cleaning up session {session_id}: {e}")

            logger.debug(f"Connection cleanup completed: {connection_id}")

        except Exception as e:
            logger.error(f"Error during connection cleanup: {e}")


# Global WebSocket manager instance
websocket_manager = WebSocketManager()


async def handle_connection(websocket: WebSocket) -> None:
    """
    Entry point for WebSocket connections.

    Args:
        websocket: WebSocket connection instance
    """
    # Initialize manager if not already done
    if not websocket_manager.asr_engine:
        try:
            await websocket_manager.initialize()
        except Exception as e:
            logger.error(f"Failed to initialize WebSocket manager: {e}")
            await websocket.close(code=1011, reason="Service initialization failed")
            return

    # Handle the connection
    await websocket_manager.handle_connection(websocket)