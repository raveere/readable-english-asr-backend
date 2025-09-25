### app/core/vocabulary_matcher.py

"""
Advanced vocabulary matching with fuzzy logic and phonetic fallback.
"""

import numpy as np
from functools import lru_cache
from typing import List, Dict, Tuple, Optional, Set
from rapidfuzz import fuzz, process
from cachetools import TTLCache
import logging

try:
    from metaphone import doublemetaphone

    METAPHONE_AVAILABLE = True
except ImportError:
    METAPHONE_AVAILABLE = False

logger = logging.getLogger(__name__)


class VocabularyMatcher:
    """Advanced vocabulary matching with multiple fallback strategies."""

    def __init__(self, vocabulary: List[str],
                 phonetic_matching: bool = True,
                 cache_size: int = 1000,
                 cache_ttl: int = 3600):
        self.exact_vocab: Set[str] = set(word.lower() for word in vocabulary)
        self.vocabulary_list = [word.lower() for word in vocabulary]

        # Performance optimization
        self.word_to_index = {word: i for i, word in enumerate(self.vocabulary_list)}

        # Initialize caching
        self.match_cache = TTLCache(maxsize=cache_size, ttl=cache_ttl)

        # Build phonetic index if available
        self.phonetic_index = {}
        if phonetic_matching and METAPHONE_AVAILABLE:
            self.phonetic_index = self._build_phonetic_index(self.vocabulary_list)

        # Matching statistics
        self.stats = {
            'exact_matches': 0,
            'fuzzy_matches': 0,
            'phonetic_matches': 0,
            'no_matches': 0,
            'cache_hits': 0
        }

    def _build_phonetic_index(self, vocabulary: List[str]) -> Dict[str, List[str]]:
        """Build phonetic index for fallback matching."""
        phonetic_map = {}

        for word in vocabulary:
            try:
                codes = doublemetaphone(word)
                for code in codes:
                    if code:
                        if code not in phonetic_map:
                            phonetic_map[code] = []
                        phonetic_map[code].append(word)
            except Exception as e:
                logger.warning(f"Phonetic encoding failed for '{word}': {e}")

        return phonetic_map

    def match_word(self, word: str,
                   fuzzy_threshold: float = 0.8,
                   phonetic_threshold: float = 0.7) -> Tuple[str, float]:
        """
        Match single word against vocabulary with multiple strategies.

        Args:
            word: Input word to match
            fuzzy_threshold: Minimum score for fuzzy matching
            phonetic_threshold: Score assigned to phonetic matches

        Returns:
            Tuple of (matched_word, confidence_score)
        """
        word_lower = word.lower().strip()

        # Check cache first
        cache_key = f"{word_lower}_{fuzzy_threshold}"
        if cache_key in self.match_cache:
            self.stats['cache_hits'] += 1
            return self.match_cache[cache_key]

        # Tier 1: Exact match
        if word_lower in self.exact_vocab:
            result = (word_lower, 1.0)
            self.stats['exact_matches'] += 1
            self.match_cache[cache_key] = result
            return result

        # Tier 2: Fuzzy matching with RapidFuzz
        try:
            fuzzy_result = process.extractOne(
                word_lower,
                self.vocabulary_list,
                scorer=fuzz.WRatio,
                score_cutoff=fuzzy_threshold * 100
            )

            if fuzzy_result:
                matched_word, score = fuzzy_result[0], fuzzy_result[1] / 100.0
                result = (matched_word, score)
                self.stats['fuzzy_matches'] += 1
                self.match_cache[cache_key] = result
                return result

        except Exception as e:
            logger.warning(f"Fuzzy matching failed for '{word}': {e}")

        # Tier 3: Phonetic matching fallback
        if self.phonetic_index and METAPHONE_AVAILABLE:
            try:
                codes = doublemetaphone(word_lower)
                for code in codes:
                    if code and code in self.phonetic_index:
                        candidates = self.phonetic_index[code]
                        if candidates:
                            result = (candidates[0], phonetic_threshold)
                            self.stats['phonetic_matches'] += 1
                            self.match_cache[cache_key] = result
                            return result
            except Exception as e:
                logger.warning(f"Phonetic matching failed for '{word}': {e}")

        # No match found
        result = (word_lower, 0.0)
        self.stats['no_matches'] += 1
        self.match_cache[cache_key] = result
        return result

    def match_text(self, text: str,
                   fuzzy_threshold: float = 0.8) -> Tuple[str, float, Dict]:
        """
        Match entire text against vocabulary.

        Args:
            text: Input text to match
            fuzzy_threshold: Minimum score for fuzzy matching

        Returns:
            Tuple of (matched_text, average_confidence, details)
        """
        if not text.strip():
            return "", 0.0, {"word_count": 0, "matches": []}

        words = text.split()
        matched_words = []
        word_scores = []
        match_details = []

        for word in words:
            matched_word, score = self.match_word(word, fuzzy_threshold)
            matched_words.append(matched_word)
            word_scores.append(score)

            match_details.append({
                "original": word,
                "matched": matched_word,
                "score": score,
                "in_vocabulary": score > 0.8
            })

        avg_score = np.mean(word_scores) if word_scores else 0.0
        matched_text = " ".join(matched_words)

        details = {
            "word_count": len(words),
            "matches": match_details,
            "vocabulary_coverage": sum(1 for s in word_scores if s > 0.8) / len(word_scores) if word_scores else 0.0
        }

        return matched_text, float(avg_score), details

    def get_statistics(self) -> Dict:
        """Get matching statistics."""
        total = sum(self.stats.values())
        return {
            **self.stats,
            "total_matches": total,
            "cache_hit_rate": self.stats['cache_hits'] / total if total > 0 else 0.0
        }

    def update_vocabulary(self, new_vocabulary: List[str]):
        """Update vocabulary and rebuild indices."""
        self.exact_vocab = set(word.lower() for word in new_vocabulary)
        self.vocabulary_list = [word.lower() for word in new_vocabulary]
        self.word_to_index = {word: i for i, word in enumerate(self.vocabulary_list)}

        # Rebuild phonetic index
        if METAPHONE_AVAILABLE:
            self.phonetic_index = self._build_phonetic_index(self.vocabulary_list)

        # Clear cache
        self.match_cache.clear()

        logger.info(f"Vocabulary updated with {len(new_vocabulary)} words")


class ConfidenceCalibrator:
    """Calibrate raw confidence scores to meaningful probabilities."""

    def __init__(self):
        self.calibration_history = []

    def calibrate_vosk_confidence(self, raw_confidence: float) -> float:
        """
        Calibrate Vosk confidence scores to probabilities.

        Vosk confidence typically ranges 0-1000, but distribution varies by model.
        """
        # Normalize to 0-1 range
        normalized = min(raw_confidence / 500.0, 2.0)  # Allow values > 1 initially

        # Apply sigmoid transformation for better probability calibration
        calibrated = 1.0 / (1.0 + np.exp(-2.0 * (normalized - 1.0)))

        return float(np.clip(calibrated, 0.0, 1.0))

    def combine_scores(self, asr_confidence: float,
                       vocab_match_score: float,
                       asr_weight: float = 0.6) -> float:
        """
        Combine ASR confidence with vocabulary match score.

        Args:
            asr_confidence: Raw ASR confidence (0-1000+ range)
            vocab_match_score: Vocabulary match score (0-1 range)
            asr_weight: Weight for ASR confidence vs vocabulary score

        Returns:
            Combined confidence score (0-1 range)
        """
        # Calibrate ASR confidence
        calibrated_asr = self.calibrate_vosk_confidence(asr_confidence)

        # Combine with configurable weighting
        vocab_weight = 1.0 - asr_weight
        combined = (asr_weight * calibrated_asr + vocab_weight * vocab_match_score)

        return float(np.clip(combined, 0.0, 1.0))