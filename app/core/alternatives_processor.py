### app/core/alternatives_processor.py

"""
Vosk n-best alternatives processor with vocabulary control.
"""

import json
import asyncio
import time
from typing import List, Dict, Optional, Any
from pathlib import Path
import logging

try:
    import vosk

    VOSK_AVAILABLE = True
except ImportError:
    VOSK_AVAILABLE = False
    vosk = None

from app.core.vocabulary_matcher import VocabularyMatcher, ConfidenceCalibrator
from app.config import settings

logger = logging.getLogger(__name__)


class VoskAlternativesProcessor:
    """Advanced Vosk processor using n-best alternatives instead of grammar."""

    def __init__(self, model_path: str, vocabulary: List[str],
                 max_alternatives: int = 5,
                 sample_rate: int = 16000):

        if not VOSK_AVAILABLE:
            raise ImportError("Vosk library not available")

        self.model_path = Path(model_path)
        self.vocabulary = vocabulary
        self.max_alternatives = max_alternatives
        self.sample_rate = sample_rate

        # Initialize components
        self.model = None
        self.recognizer = None
        self.vocab_matcher = VocabularyMatcher(vocabulary)
        self.confidence_calibrator = ConfidenceCalibrator()

        # Performance tracking
        self.stats = {
            'total_requests': 0,
            'successful_matches': 0,
            'fallback_used': 0,
            'processing_times': [],
            'confidence_scores': []
        }

        self._initialized = False

    async def initialize(self) -> None:
        """Initialize Vosk model and recognizer."""
        if self._initialized:
            return

        if not self.model_path.exists():
            raise FileNotFoundError(f"Vosk model not found: {self.model_path}")

        try:
            # Suppress Vosk logs
            vosk.SetLogLevel(-1)

            # Load model in thread pool to avoid blocking
            loop = asyncio.get_event_loop()
            self.model = await loop.run_in_executor(
                None, lambda: vosk.Model(str(self.model_path))
            )

            # Create recognizer with alternatives enabled
            self.recognizer = vosk.KaldiRecognizer(self.model, self.sample_rate)

            # Configure for alternatives
            self.recognizer.SetMaxAlternatives(self.max_alternatives)
            self.recognizer.SetWords(True)  # Enable word-level confidence

            self._initialized = True
            logger.info(f"Vosk alternatives processor initialized: {self.model_path}")
            logger.info(f"Max alternatives: {self.max_alternatives}")

        except Exception as e:
            logger.error(f"Failed to initialize Vosk processor: {e}")
            raise

    async def process_audio(self, audio_chunk: bytes) -> Dict[str, Any]:
        """
        Process audio and return n-best alternatives with vocabulary matching.

        Args:
            audio_chunk: Raw audio data

        Returns:
            Dictionary with processed results
        """
        if not self._initialized:
            raise RuntimeError("Processor not initialized")

        start_time = time.time()
        self.stats['total_requests'] += 1

        try:
            # Run Vosk processing in thread pool
            loop = asyncio.get_event_loop()
            is_final = await loop.run_in_executor(
                None, self.recognizer.AcceptWaveform, audio_chunk
            )

            if is_final:
                # Get final result with alternatives
                result_json = await loop.run_in_executor(
                    None, self.recognizer.Result
                )
                result = json.loads(result_json)

                # Process alternatives
                processed_result = await self._process_alternatives(result)
                processing_time = time.time() - start_time

                self.stats['processing_times'].append(processing_time)

                return {
                    'type': 'final',
                    'result': processed_result,
                    'processing_time': processing_time,
                    'timestamp': time.time()
                }
            else:
                # Get partial result
                partial_json = await loop.run_in_executor(
                    None, self.recognizer.PartialResult
                )
                partial = json.loads(partial_json)

                return {
                    'type': 'partial',
                    'text': partial.get('partial', ''),
                    'timestamp': time.time()
                }

        except Exception as e:
            logger.error(f"Audio processing error: {e}")
            return {
                'type': 'error',
                'error': str(e),
                'timestamp': time.time()
            }

    async def _process_alternatives(self, vosk_result: Dict) -> Dict[str, Any]:
        """Process Vosk alternatives with vocabulary matching."""
        alternatives = vosk_result.get('alternatives', [])

        if not alternatives:
            # Fallback to single result
            text = vosk_result.get('text', '')
            if text:
                alternatives = [{'text': text, 'confidence': 0.5}]
            else:
                return {
                    'status': 'no_speech',
                    'alternatives': [],
                    'best_match': None
                }

        # Process each alternative
        enhanced_alternatives = []

        for i, alt in enumerate(alternatives):
            text = alt.get('text', '').strip()
            raw_confidence = alt.get('confidence', 0.0)

            if not text:
                continue

            # Apply vocabulary matching
            matched_text, vocab_score, match_details = self.vocab_matcher.match_text(text)

            # Combine scores
            combined_confidence = self.confidence_calibrator.combine_scores(
                raw_confidence, vocab_score
            )

            enhanced_alternatives.append({
                'rank': i + 1,
                'original_text': text,
                'matched_text': matched_text,
                'raw_confidence': raw_confidence,
                'vocab_match_score': vocab_score,
                'combined_confidence': combined_confidence,
                'match_details': match_details,
                'in_vocabulary': vocab_score > 0.8
            })

        # Sort by combined confidence
        enhanced_alternatives.sort(
            key=lambda x: x['combined_confidence'],
            reverse=True
        )

        # Determine best match
        best_match = enhanced_alternatives[0] if enhanced_alternatives else None

        # Update statistics
        if best_match:
            self.stats['confidence_scores'].append(best_match['combined_confidence'])
            if best_match['in_vocabulary']:
                self.stats['successful_matches'] += 1
            elif any(alt['in_vocabulary'] for alt in enhanced_alternatives):
                self.stats['fallback_used'] += 1

        return {
            'status': 'success' if best_match else 'no_alternatives',
            'alternatives': enhanced_alternatives,
            'best_match': best_match,
            'vocabulary_stats': self.vocab_matcher.get_statistics()
        }

    async def finalize(self) -> Dict[str, Any]:
        """Get final result and clean up."""
        if not self._initialized:
            return {'text': ''}

        try:
            loop = asyncio.get_event_loop()
            result_json = await loop.run_in_executor(
                None, self.recognizer.FinalResult
            )
            result = json.loads(result_json)

            if result.get('text'):
                return await self._process_alternatives(result)
            else:
                return {'text': '', 'alternatives': []}

        except Exception as e:
            logger.error(f"Finalization error: {e}")
            return {'text': '', 'error': str(e)}

    def get_statistics(self) -> Dict[str, Any]:
        """Get processing statistics."""
        processing_times = self.stats['processing_times']
        confidence_scores = self.stats['confidence_scores']

        return {
            'requests': self.stats['total_requests'],
            'successful_matches': self.stats['successful_matches'],
            'fallback_used': self.stats['fallback_used'],
            'success_rate': (
                self.stats['successful_matches'] / self.stats['total_requests']
                if self.stats['total_requests'] > 0 else 0.0
            ),
            'avg_processing_time': (
                sum(processing_times) / len(processing_times)
                if processing_times else 0.0
            ),
            'avg_confidence': (
                sum(confidence_scores) / len(confidence_scores)
                if confidence_scores else 0.0
            ),
            'vocabulary_stats': self.vocab_matcher.get_statistics()
        }

    def cleanup(self):
        """Clean up resources."""
        self.recognizer = None
        self.model = None
        self._initialized = False