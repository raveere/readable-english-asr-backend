### app/core/asr_engine.py

# Replace the entire file with this updated version
"""
Production-ready ASR engine with n-best alternatives and vocabulary control.
"""

import asyncio
import json
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any, Dict, List, Optional, Union
import numpy as np
import logging

from app.config import settings
from app.core.production_pipeline import ProductionASRPipeline, ASRResult
from app.ml_models.model_loader import ModelLoader, ModelLoadError
from app.models.session import Session, RecognitionMode, SessionState
from app.utils.logger import get_logger

logger = get_logger(__name__)

# ============================================================================
# MODEL CONFIGURATION
# ============================================================================

VOSK_MODEL_CONFIG = {
    "name": "vosk-model-small-en-us-0.15",
    "supports_alternatives": True,  # Changed from supports_grammar
    "max_alternatives": 5,
    "download_url": "https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip",
    "memory_usage": "300MB",
    "accuracy": "baseline with n-best alternatives"
}


class ASRError(Exception):
    """Base exception for ASR operations."""
    pass


class ModelNotAvailableError(ASRError):
    """Raised when required model is not available."""
    pass


class AudioProcessingError(ASRError):
    """Raised when audio processing fails."""
    pass


class RecognitionResult:
    """Enhanced recognition result with alternatives support."""

    def __init__(
            self,
            text: str,
            confidence: float = 0.8,
            is_final: bool = False,
            alternatives: Optional[List[Dict[str, Any]]] = None,
            word_timings: Optional[List[Dict[str, Any]]] = None,
            metadata: Optional[Dict[str, Any]] = None
    ):
        self.text = text
        self.confidence = confidence
        self.is_final = is_final
        self.alternatives = alternatives or []
        self.word_timings = word_timings or []
        self.metadata = metadata or {}
        self.timestamp = time.time()

    def json(self) -> str:
        """Return JSON representation."""
        return json.dumps({
            "text": self.text,
            "confidence": self.confidence,
            "is_final": self.is_final,
            "alternatives": self.alternatives,
            "word_timings": self.word_timings,
            "metadata": self.metadata,
            "timestamp": self.timestamp
        })


class ASREngine:
    """
    Production ASR engine using n-best alternatives with vocabulary control.
    """

    def __init__(self):
        self._initialized = False
        self._session_pipelines: Dict[str, ProductionASRPipeline] = {}
        self._thread_pool = ThreadPoolExecutor(max_workers=4)
        self._default_confidence = 0.8

    async def initialize(self) -> None:
        """Initialize ASR engine."""
        if self._initialized:
            logger.warning("ASR Engine already initialized")
            return

        try:
            logger.info("Initializing ASR Engine with n-best alternatives...")
            logger.info(f"Using model: {VOSK_MODEL_CONFIG['name']}")
            logger.info(f"Max alternatives: {VOSK_MODEL_CONFIG['max_alternatives']}")

            # Initialize resources
            await self._initialize_resources()

            self._initialized = True
            logger.info("ASR Engine initialized successfully")

        except Exception as e:
            logger.error(f"Failed to initialize ASR Engine: {e}")
            await self._cleanup_resources()
            raise ASRError(f"ASR Engine initialization failed: {e}") from e

    async def _initialize_resources(self) -> None:
        """Initialize additional resources."""
        self._thread_pool = ThreadPoolExecutor(
            max_workers=min(4, settings.models.batch_size)
        )
        logger.debug("Thread pool initialized for ASR processing")

    def _has_voice_activity(self, audio_chunk: np.ndarray) -> bool:
        """Simple VAD check."""
        rms = np.sqrt(np.mean(audio_chunk ** 2))
        zero_crossings = np.sum(np.diff(np.signbit(audio_chunk)))
        zcr = zero_crossings / len(audio_chunk) if len(audio_chunk) > 0 else 0

        energy_threshold = 0.005
        zcr_threshold = 0.008

        return rms > energy_threshold and zcr > zcr_threshold

    async def get_session_pipeline(self, session: Session) -> ProductionASRPipeline:
        """Get or create a pipeline for the session."""
        if not self._initialized:
            raise ASRError("ASR Engine not initialized")

        if session.id not in self._session_pipelines:
            try:
                model_path = self._get_model_path()
                vocabulary = self._get_session_vocabulary(session)

                pipeline = ProductionASRPipeline(
                    model_path=model_path,
                    vocabulary=vocabulary,
                    max_alternatives=VOSK_MODEL_CONFIG['max_alternatives']
                )

                await pipeline.initialize()
                self._session_pipelines[session.id] = pipeline

                logger.debug(f"Created pipeline for session {session.id}")

            except Exception as e:
                logger.error(f"Failed to create pipeline for session {session.id}: {e}")
                raise ASRError(f"Pipeline creation failed: {e}") from e

        return self._session_pipelines[session.id]

    def _get_session_vocabulary(self, session: Session) -> List[str]:
        """Get vocabulary for session."""
        if (hasattr(session, 'expected_content') and
                session.expected_content and
                hasattr(session.expected_content, 'items')):
            return session.expected_content.items

        # Default vocabulary for fallback
        return [
            "hello", "world", "speech", "recognition", "test",
            "good", "morning", "afternoon", "evening", "night",
            "yes", "no", "please", "thank", "you"
        ]

    def _get_model_path(self) -> str:
        """Get model path from configuration."""
        model_name = VOSK_MODEL_CONFIG["name"]
        vosk_model_path = settings.models.model_dir / model_name

        if vosk_model_path.exists():
            return str(vosk_model_path)

        default_path = Path("models") / model_name
        if default_path.exists():
            return str(default_path)

        raise ModelNotAvailableError(f"Vosk model '{model_name}' not found")

    async def process_audio(
            self,
            session: Session,
            audio_chunk: np.ndarray
    ) -> Optional[RecognitionResult]:
        """Process audio chunk with n-best alternatives."""
        if not self._initialized:
            raise ASRError("ASR Engine not initialized")

        try:
            # Check for voice activity
            if not self._has_voice_activity(audio_chunk):
                return None

            # Get session pipeline
            pipeline = await self.get_session_pipeline(session)

            # Prepare audio data
            audio_data = self._prepare_audio_data(audio_chunk)

            # Process with alternatives
            asr_result = await pipeline.process_with_fallback(audio_data)

            # Convert to RecognitionResult
            result = self._create_recognition_result(session, asr_result, audio_chunk)

            if result and result.text.strip():
                logger.debug(f"ASR result for session {session.id}: {result.text[:50]}...")
                return result

            return None

        except Exception as e:
            logger.error(f"Audio processing error for session {session.id}: {e}")
            raise AudioProcessingError(f"Failed to process audio: {e}") from e

    def _prepare_audio_data(self, audio_chunk: np.ndarray) -> bytes:
        """Prepare audio data for processing."""
        if len(audio_chunk) == 0:
            raise AudioProcessingError("Empty audio chunk")

        # Convert to int16 format
        if audio_chunk.dtype == np.float32:
            audio_chunk = np.clip(audio_chunk, -1.0, 1.0)
            audio_int16 = (audio_chunk * 32767).astype(np.int16)
        elif audio_chunk.dtype == np.int16:
            audio_int16 = audio_chunk
        else:
            audio_float = audio_chunk.astype(np.float32)
            if audio_float.max() > 1.0:
                audio_float = audio_float / np.max(np.abs(audio_float))
            audio_int16 = (audio_float * 32767).astype(np.int16)

        return audio_int16.tobytes()

    def _create_recognition_result(
            self,
            session: Session,
            asr_result: ASRResult,
            audio_chunk: np.ndarray
    ) -> Optional[RecognitionResult]:
        """Create RecognitionResult from ASRResult."""

        if asr_result.status == 'error':
            return None

        if asr_result.status == 'partial':
            return RecognitionResult(
                text=asr_result.text,
                confidence=asr_result.confidence,
                is_final=False,
                metadata={
                    "mode": session.mode,
                    "model": VOSK_MODEL_CONFIG["name"],
                    "status": asr_result.status
                }
            )

        if not asr_result.text:
            return None

        # Apply mode-specific processing
        processed_result = self._apply_mode_processing(
            session, asr_result.text, asr_result.confidence, True
        )

        return RecognitionResult(
            text=processed_result["text"],
            confidence=processed_result["confidence"],
            is_final=True,
            alternatives=asr_result.alternatives,
            metadata={
                "mode": session.mode,
                "model": VOSK_MODEL_CONFIG["name"],
                "status": asr_result.status,
                "processing_time": asr_result.processing_time,
                "fallback_reason": asr_result.fallback_reason,
                "warning": asr_result.warning,
                **asr_result.metadata
            }
        )

    def _apply_mode_processing(
            self,
            session: Session,
            text: str,
            confidence: float,
            is_final: bool
    ) -> Dict[str, Any]:
        """Apply mode-specific processing."""
        if session.mode == "decode":
            return self._process_decode_mode(session, text, confidence)
        elif session.mode == "vocabulary":
            return self._process_vocabulary_mode(session, text, confidence)
        elif session.mode == "fluency":
            return self._process_fluency_mode(session, text, confidence)
        else:
            return {"text": text, "confidence": confidence}

    def _process_decode_mode(self, session: Session, text: str, confidence: float) -> Dict[str, Any]:
        """Process text for decode mode."""
        # Enhanced processing already done in vocabulary matcher
        return {"text": text, "confidence": confidence}

    def _process_vocabulary_mode(self, session: Session, text: str, confidence: float) -> Dict[str, Any]:
        """Process text for vocabulary mode."""
        return {"text": text, "confidence": confidence}

    def _process_fluency_mode(self, session: Session, text: str, confidence: float) -> Dict[str, Any]:
        """Process text for fluency mode."""
        return {"text": text, "confidence": confidence}

    async def finalize_utterance(self, session: Session) -> Optional[RecognitionResult]:
        """Finalize utterance and get final result."""
        try:
            if session.id not in self._session_pipelines:
                return None

            pipeline = self._session_pipelines[session.id]

            # Get session statistics
            session_stats = await pipeline.finalize_session()

            return RecognitionResult(
                text="",
                confidence=0.0,
                is_final=True,
                metadata={
                    "mode": session.mode,
                    "model": VOSK_MODEL_CONFIG["name"],
                    "session_finalized": True,
                    "session_stats": session_stats
                }
            )

        except Exception as e:
            logger.error(f"Error finalizing utterance for session {session.id}: {e}")
            return None

    async def cleanup_session(self, session_id: str) -> None:
        """Clean up resources for a session."""
        try:
            if session_id in self._session_pipelines:
                pipeline = self._session_pipelines[session_id]
                pipeline.cleanup()
                del self._session_pipelines[session_id]
                logger.debug(f"Cleaned up pipeline for session {session_id}")
        except Exception as e:
            logger.error(f"Error cleaning up session {session_id}: {e}")

    async def _cleanup_resources(self) -> None:
        """Clean up all ASR engine resources."""
        # Clean up all session pipelines
        for session_id in list(self._session_pipelines.keys()):
            await self.cleanup_session(session_id)

        # Shutdown thread pool
        if self._thread_pool:
            self._thread_pool.shutdown(wait=True)
            self._thread_pool = None

        self._initialized = False
        logger.info("ASR Engine resources cleaned up")

    def get_engine_status(self) -> Dict[str, Any]:
        """Get current engine status."""
        return {
            "initialized": self._initialized,
            "active_sessions": len(self._session_pipelines),
            "current_model": VOSK_MODEL_CONFIG["name"],
            "supports_alternatives": VOSK_MODEL_CONFIG["supports_alternatives"],
            "max_alternatives": VOSK_MODEL_CONFIG["max_alternatives"],
            "memory_usage": VOSK_MODEL_CONFIG["memory_usage"],
            "accuracy": VOSK_MODEL_CONFIG["accuracy"],
            "thread_pool_active": self._thread_pool is not None,
            "default_confidence": self._default_confidence,
        }
