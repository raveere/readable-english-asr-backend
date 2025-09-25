### app/core/production_pipeline.py

"""
Production ASR pipeline with multi-tier fallback and performance optimization.
"""

import asyncio
import time
import logging
from typing import Dict, List, Optional, Any
from dataclasses import dataclass

from app.core.alternatives_processor import VoskAlternativesProcessor
from app.config import settings

logger = logging.getLogger(__name__)


@dataclass
class ASRResult:
    """Standardized ASR result structure."""
    status: str
    text: str
    confidence: float
    alternatives: List[Dict] = None
    processing_time: float = 0.0
    fallback_reason: Optional[str] = None
    warning: Optional[str] = None
    error: Optional[str] = None
    metadata: Dict = None


class ProductionASRPipeline:
    """Production-ready ASR pipeline with intelligent fallback mechanisms."""

    def __init__(self, model_path: str, vocabulary: List[str],
                 max_alternatives: int = 5,
                 high_confidence_threshold: float = 0.8,
                 min_vocab_threshold: float = 0.9):

        self.model_path = model_path
        self.vocabulary = vocabulary
        self.max_alternatives = max_alternatives
        self.high_confidence_threshold = high_confidence_threshold
        self.min_vocab_threshold = min_vocab_threshold

        # Initialize processor
        self.processor = VoskAlternativesProcessor(
            model_path=model_path,
            vocabulary=vocabulary,
            max_alternatives=max_alternatives
        )

        # Performance metrics
        self.metrics = {
            'total_requests': 0,
            'high_confidence_results': 0,
            'fallback_used': 0,
            'vocabulary_matched': 0,
            'low_confidence_results': 0,
            'errors': 0,
            'processing_times': []
        }

        self._initialized = False

    async def initialize(self) -> None:
        """Initialize the pipeline."""
        if self._initialized:
            return

        await self.processor.initialize()
        self._initialized = True
        logger.info("Production ASR pipeline initialized")

    async def process_with_fallback(self, audio_data: bytes) -> ASRResult:
        """
        Process audio with intelligent multi-tier fallback.

        Args:
            audio_data: Raw audio bytes

        Returns:
            ASRResult with processed output
        """
        if not self._initialized:
            raise RuntimeError("Pipeline not initialized")

        start_time = time.time()
        self.metrics['total_requests'] += 1

        try:
            # Primary processing with n-best alternatives
            result = await self.processor.process_audio(audio_data)

            if result['type'] == 'error':
                self.metrics['errors'] += 1
                return ASRResult(
                    status='error',
                    text='',
                    confidence=0.0,
                    error=result.get('error', 'Unknown error'),
                    processing_time=time.time() - start_time
                )

            if result['type'] == 'partial':
                return ASRResult(
                    status='partial',
                    text=result.get('text', ''),
                    confidence=0.5,
                    processing_time=time.time() - start_time
                )

            # Process final result
            processed_result = result.get('result', {})
            alternatives = processed_result.get('alternatives', [])

            if not alternatives:
                return await self._handle_no_alternatives(audio_data, start_time)

            # Apply multi-tier decision logic
            return await self._apply_decision_logic(
                alternatives, processed_result, start_time
            )

        except Exception as e:
            self.metrics['errors'] += 1
            logger.error(f"Pipeline processing error: {e}")

            return ASRResult(
                status='error',
                text='',
                confidence=0.0,
                error=str(e),
                processing_time=time.time() - start_time
            )

    async def _apply_decision_logic(self, alternatives: List[Dict],
                                    processed_result: Dict,
                                    start_time: float) -> ASRResult:
        """Apply intelligent decision logic to select best result."""

        best_alternative = alternatives[0] if alternatives else None

        if not best_alternative:
            return ASRResult(
                status='no_alternatives',
                text='',
                confidence=0.0,
                processing_time=time.time() - start_time
            )

        processing_time = time.time() - start_time
        self.metrics['processing_times'].append(processing_time)

        # Tier 1: High confidence result
        if self._is_high_confidence(best_alternative):
            self.metrics['high_confidence_results'] += 1

            return ASRResult(
                status='high_confidence',
                text=best_alternative['matched_text'],
                confidence=best_alternative['combined_confidence'],
                alternatives=alternatives[:3],  # Return top 3
                processing_time=processing_time,
                metadata=best_alternative.get('match_details', {})
            )

        # Tier 2: Strong vocabulary match in alternatives
        vocab_match = self._find_strong_vocabulary_match(alternatives)

        if vocab_match:
            self.metrics['vocabulary_matched'] += 1

            return ASRResult(
                status='vocabulary_matched',
                text=vocab_match['matched_text'],
                confidence=vocab_match['combined_confidence'],
                alternatives=alternatives[:3],
                processing_time=processing_time,
                fallback_reason='selected_vocabulary_match',
                metadata=vocab_match.get('match_details', {})
            )

        # Tier 3: Best effort with warning
        self.metrics['low_confidence_results'] += 1

        return ASRResult(
            status='low_confidence',
            text=best_alternative['matched_text'],
            confidence=best_alternative['combined_confidence'],
            alternatives=alternatives,
            processing_time=processing_time,
            warning='Low confidence result - manual verification recommended',
            metadata=best_alternative.get('match_details', {})
        )

    def _is_high_confidence(self, alternative: Dict) -> bool:
        """Check if alternative meets high confidence criteria."""
        return (
                alternative['combined_confidence'] >= self.high_confidence_threshold and
                alternative['vocab_match_score'] >= 0.8
        )

    def _find_strong_vocabulary_match(self, alternatives: List[Dict]) -> Optional[Dict]:
        """Find alternative with strong vocabulary match."""
        for alt in alternatives:
            if alt['vocab_match_score'] >= self.min_vocab_threshold:
                return alt
        return None

    async def _handle_no_alternatives(self, audio_data: bytes,
                                      start_time: float) -> ASRResult:
        """Handle case when no alternatives are generated."""
        processing_time = time.time() - start_time

        return ASRResult(
            status='no_speech_detected',
            text='',
            confidence=0.0,
            processing_time=processing_time,
            warning='No speech alternatives generated'
        )

    async def finalize_session(self) -> Dict[str, Any]:
        """Get final session statistics."""
        processor_stats = self.processor.get_statistics()

        total_requests = self.metrics['total_requests']
        avg_processing_time = (
            sum(self.metrics['processing_times']) / len(self.metrics['processing_times'])
            if self.metrics['processing_times'] else 0.0
        )

        return {
            'session_metrics': self.metrics,
            'processor_stats': processor_stats,
            'performance': {
                'total_requests': total_requests,
                'success_rate': (
                    (total_requests - self.metrics['errors']) / total_requests
                    if total_requests > 0 else 0.0
                ),
                'avg_processing_time': avg_processing_time,
                'high_confidence_rate': (
                    self.metrics['high_confidence_results'] / total_requests
                    if total_requests > 0 else 0.0
                )
            }
        }

    def cleanup(self):
        """Clean up pipeline resources."""
        if self.processor:
            self.processor.cleanup()
        self._initialized = False
        logger.info("Production ASR pipeline cleaned up")
