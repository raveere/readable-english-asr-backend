# app/models/recognition.py
"""
Comprehensive recognition models for ASR results with validation,
integration support, and production-ready features.
"""

import json
import time
from datetime import datetime
from typing import Any, Dict, List, Optional, Union

from pydantic import BaseModel, Field, computed_field, field_validator, model_validator

from app.config import settings


class PhonemeInfo(BaseModel):
    """
    Phoneme-level recognition information with timing and confidence.
    """

    phoneme: str = Field(..., min_length=1, max_length=10, description="Phoneme symbol")
    start_time: float = Field(..., ge=0.0, description="Start time in seconds")
    end_time: float = Field(..., ge=0.0, description="End time in seconds")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Recognition confidence")

    # Additional phoneme features
    stress_level: Optional[int] = Field(None, ge=0, le=3, description="Stress level (0-3)")
    pitch_hz: Optional[float] = Field(None, gt=0, description="Fundamental frequency in Hz")
    intensity_db: Optional[float] = Field(None, description="Intensity in decibels")

    @field_validator("end_time")
    @classmethod
    def validate_end_time(cls, v: float, info) -> float:
        """Ensure end time is after start time."""
        if hasattr(info.data, 'start_time') and v <= info.data['start_time']:
            raise ValueError("End time must be after start time")
        return v

    @computed_field
    @property
    def duration(self) -> float:
        """Calculate phoneme duration in seconds."""
        return self.end_time - self.start_time

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "phoneme": self.phoneme,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "duration": self.duration,
            "confidence": self.confidence,
            "stress_level": self.stress_level,
            "pitch_hz": self.pitch_hz,
            "intensity_db": self.intensity_db,
        }


class SyllableBoundary(BaseModel):
    """
    Syllable boundary information within words.
    """

    position: int = Field(..., ge=0, description="Character position in word")
    time: float = Field(..., ge=0.0, description="Boundary time in seconds")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Boundary confidence")
    boundary_type: str = Field(default="syllable", description="Type of boundary")

    # Prosodic features at boundary
    pitch_change: Optional[float] = Field(None, description="Pitch change at boundary")
    duration_ratio: Optional[float] = Field(None, gt=0, description="Duration ratio")

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "position": self.position,
            "time": self.time,
            "confidence": self.confidence,
            "boundary_type": self.boundary_type,
            "pitch_change": self.pitch_change,
            "duration_ratio": self.duration_ratio,
        }


class WordTiming(BaseModel):
    """
    Word-level timing, confidence, and phonetic information.
    """

    word: str = Field(..., min_length=1, max_length=100, description="Recognized word")
    start_time: float = Field(..., ge=0.0, description="Word start time in seconds")
    end_time: float = Field(..., ge=0.0, description="Word end time in seconds")
    confidence: float = Field(..., ge=0.0, le=1.0, description="Word recognition confidence")

    # Phonetic breakdown
    phonemes: List[PhonemeInfo] = Field(default_factory=list, description="Phoneme-level information")

    # Alternative recognitions
    alternatives: List[str] = Field(default_factory=list, max_length=10, description="Alternative word recognitions")

    # Word-level features
    stress_pattern: Optional[str] = Field(None, description="Stress pattern for the word")
    pronunciation_variant: Optional[str] = Field(None, description="Pronunciation variant identifier")

    # Quality metrics
    acoustic_score: Optional[float] = Field(None, description="Acoustic model score")
    language_score: Optional[float] = Field(None, description="Language model score")

    @field_validator("end_time")
    @classmethod
    def validate_end_time(cls, v: float, info) -> float:
        """Ensure end time is after start time."""
        if hasattr(info.data, 'start_time') and v <= info.data['start_time']:
            raise ValueError("End time must be after start time")
        return v

    @field_validator("phonemes")
    @classmethod
    def validate_phonemes_timing(cls, v: List[PhonemeInfo], info) -> List[PhonemeInfo]:
        """Validate phoneme timing consistency."""
        if not v:
            return v

        # Check phoneme timing order
        for i in range(len(v) - 1):
            if v[i].end_time > v[i + 1].start_time:
                raise ValueError(f"Overlapping phonemes at index {i}")

        # Check phonemes are within word boundaries
        word_start = info.data.get('start_time', 0)
        word_end = info.data.get('end_time', float('inf'))

        if v[0].start_time < word_start - 0.01:  # 10ms tolerance
            raise ValueError("First phoneme starts before word")

        if v[-1].end_time > word_end + 0.01:  # 10ms tolerance
            raise ValueError("Last phoneme ends after word")

        return v

    @computed_field
    @property
    def duration(self) -> float:
        """Calculate word duration in seconds."""
        return self.end_time - self.start_time

    @computed_field
    @property
    def phoneme_count(self) -> int:
        """Get number of phonemes in the word."""
        return len(self.phonemes)

    @computed_field
    @property
    def speaking_rate(self) -> float:
        """Calculate speaking rate in phonemes per second."""
        if self.duration <= 0:
            return 0.0
        return self.phoneme_count / self.duration

    def get_phoneme_at_time(self, time: float) -> Optional[PhonemeInfo]:
        """Get phoneme active at a specific time."""
        for phoneme in self.phonemes:
            if phoneme.start_time <= time <= phoneme.end_time:
                return phoneme
        return None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "word": self.word,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "duration": self.duration,
            "confidence": self.confidence,
            "phoneme_count": self.phoneme_count,
            "speaking_rate": self.speaking_rate,
            "phonemes": [p.to_dict() for p in self.phonemes],
            "alternatives": self.alternatives,
            "stress_pattern": self.stress_pattern,
            "acoustic_score": self.acoustic_score,
            "language_score": self.language_score,
        }


class ProsodyInfo(BaseModel):
    """
    Prosodic features for speech segments.
    """

    # Fundamental frequency (pitch)
    pitch_contour: List[float] = Field(default_factory=list, description="Pitch values over time (Hz)")
    pitch_mean: Optional[float] = Field(None, gt=0, description="Mean pitch in Hz")
    pitch_std: Optional[float] = Field(None, ge=0, description="Pitch standard deviation")
    pitch_range: Optional[float] = Field(None, ge=0, description="Pitch range (max - min)")

    # Energy/intensity
    energy_contour: List[float] = Field(default_factory=list, description="Energy values over time (dB)")
    energy_mean: Optional[float] = Field(None, description="Mean energy in dB")
    energy_std: Optional[float] = Field(None, ge=0, description="Energy standard deviation")

    # Speaking rate
    speaking_rate: Optional[float] = Field(None, gt=0, description="Speaking rate in words/syllables per second")
    pause_count: Optional[int] = Field(None, ge=0, description="Number of pauses detected")
    pause_duration: Optional[float] = Field(None, ge=0, description="Total pause duration in seconds")

    # Voice quality
    jitter: Optional[float] = Field(None, ge=0, le=1, description="Pitch jitter")
    shimmer: Optional[float] = Field(None, ge=0, le=1, description="Amplitude shimmer")

    @computed_field
    @property
    def has_pitch_data(self) -> bool:
        """Check if pitch data is available."""
        return len(self.pitch_contour) > 0 or self.pitch_mean is not None

    @computed_field
    @property
    def has_energy_data(self) -> bool:
        """Check if energy data is available."""
        return len(self.energy_contour) > 0 or self.energy_mean is not None

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "pitch_mean": self.pitch_mean,
            "pitch_std": self.pitch_std,
            "pitch_range": self.pitch_range,
            "energy_mean": self.energy_mean,
            "energy_std": self.energy_std,
            "speaking_rate": self.speaking_rate,
            "pause_count": self.pause_count,
            "pause_duration": self.pause_duration,
            "jitter": self.jitter,
            "shimmer": self.shimmer,
            "has_pitch_data": self.has_pitch_data,
            "has_energy_data": self.has_energy_data,
        }


class RecognitionResult(BaseModel):
    """
    Comprehensive recognition result for speech segments with timing,
    confidence, prosodic features, and quality metrics.
    """

    # Core recognition content
    text: str = Field(..., max_length=10000, description="Recognized text")
    words: List[WordTiming] = Field(default_factory=list, description="Word-level timing and information")

    # Syllable information
    syllable_boundaries: List[SyllableBoundary] = Field(
        default_factory=list,
        description="Syllable boundary information"
    )

    # Prosodic features
    prosody: Optional[ProsodyInfo] = Field(None, description="Prosodic feature information")

    # Temporal information
    segment_id: str = Field(..., description="Unique segment identifier")
    start_time: float = Field(..., ge=0.0, description="Segment start time in seconds")
    end_time: float = Field(..., ge=0.0, description="Segment end time in seconds")

    # Recognition metadata
    mode: str = Field(..., description="Recognition mode (decode/vocabulary/fluency)")
    timestamp: datetime = Field(default_factory=datetime.utcnow, description="Recognition timestamp")

    # Quality and confidence scores
    overall_confidence: float = Field(..., ge=0.0, le=1.0, description="Overall recognition confidence")
    acoustic_score: float = Field(..., description="Acoustic model score")
    language_score: Optional[float] = Field(None, description="Language model score")

    # Processing information
    processing_time_ms: Optional[float] = Field(None, ge=0, description="Processing time in milliseconds")
    model_version: Optional[str] = Field(None, description="Model version used")

    # Alternative hypotheses
    alternatives: List[str] = Field(default_factory=list, max_length=5, description="Alternative text hypotheses")

    # Quality flags
    is_final: bool = Field(default=True, description="Whether this is a final result")
    has_speech: bool = Field(default=True, description="Whether speech was detected")
    quality_flags: Dict[str, bool] = Field(default_factory=dict, description="Quality assessment flags")

    class Config:
        """Pydantic configuration."""
        json_encoders = {
            datetime: lambda v: v.isoformat() if v else None,
        }
        validate_assignment = True

    @field_validator("end_time")
    @classmethod
    def validate_end_time(cls, v: float, info) -> float:
        """Ensure end time is after start time."""
        if hasattr(info.data, 'start_time') and v <= info.data['start_time']:
            raise ValueError("End time must be after start time")
        return v

    @field_validator("words")
    @classmethod
    def validate_words_timing(cls, v: List[WordTiming], info) -> List[WordTiming]:
        """Validate word timing consistency."""
        if not v:
            return v

        segment_start = info.data.get('start_time', 0)
        segment_end = info.data.get('end_time', float('inf'))

        # Check word timing order and boundaries
        for i, word in enumerate(v):
            # Check word is within segment
            if word.start_time < segment_start - 0.01:  # 10ms tolerance
                raise ValueError(f"Word {i} starts before segment")
            if word.end_time > segment_end + 0.01:
                raise ValueError(f"Word {i} ends after segment")

            # Check word order
            if i > 0 and word.start_time < v[i - 1].end_time - 0.01:
                raise ValueError(f"Overlapping words at index {i}")

        return v

    @model_validator(mode="after")
    def validate_consistency(self) -> "RecognitionResult":
        """Validate overall result consistency."""
        # Check text matches words
        if self.words:
            word_text = " ".join(word.word for word in self.words)
            if word_text.lower() != self.text.lower():
                # Allow some flexibility for punctuation differences
                import re
                normalized_text = re.sub(r'[^\w\s]', '', self.text.lower())
                normalized_words = re.sub(r'[^\w\s]', '', word_text.lower())
                if normalized_text != normalized_words:
                    raise ValueError("Text does not match concatenated words")

        # Validate syllable boundaries
        for boundary in self.syllable_boundaries:
            if boundary.time < self.start_time or boundary.time > self.end_time:
                raise ValueError("Syllable boundary outside segment time range")

        return self

    @computed_field
    @property
    def duration(self) -> float:
        """Calculate segment duration in seconds."""
        return self.end_time - self.start_time

    @computed_field
    @property
    def word_count(self) -> int:
        """Get number of words in the result."""
        return len(self.words)

    @computed_field
    @property
    def character_count(self) -> int:
        """Get number of characters in the text."""
        return len(self.text)

    @computed_field
    @property
    def average_word_confidence(self) -> float:
        """Calculate average confidence across all words."""
        if not self.words:
            return self.overall_confidence
        return sum(word.confidence for word in self.words) / len(self.words)

    @computed_field
    @property
    def speaking_rate_wpm(self) -> float:
        """Calculate speaking rate in words per minute."""
        if self.duration <= 0:
            return 0.0
        return (self.word_count / self.duration) * 60.0

    def get_word_at_time(self, time: float) -> Optional[WordTiming]:
        """Get word active at a specific time."""
        for word in self.words:
            if word.start_time <= time <= word.end_time:
                return word
        return None

    def get_words_in_range(self, start_time: float, end_time: float) -> List[WordTiming]:
        """Get all words that overlap with the given time range."""
        return [
            word for word in self.words
            if not (word.end_time <= start_time or word.start_time >= end_time)
        ]

    def calculate_quality_score(self) -> float:
        """
        Calculate an overall quality score based on multiple factors.

        Returns:
            Quality score between 0.0 and 1.0
        """
        factors = []

        # Confidence factor
        factors.append(self.overall_confidence)

        # Word confidence consistency
        if self.words:
            word_confidences = [w.confidence for w in self.words]
            word_consistency = 1.0 - (max(word_confidences) - min(word_confidences))
            factors.append(max(0.0, word_consistency))

        # Acoustic score factor (normalize to 0-1 range)
        if self.acoustic_score is not None:
            normalized_acoustic = max(0.0, min(1.0, (self.acoustic_score + 10) / 20))
            factors.append(normalized_acoustic)

        # Speaking rate factor (penalize very fast or very slow speech)
        if self.word_count > 0:
            normal_wpm_range = (120, 180)  # Normal speaking rate
            rate_factor = 1.0
            if self.speaking_rate_wpm < normal_wpm_range[0]:
                rate_factor = self.speaking_rate_wpm / normal_wpm_range[0]
            elif self.speaking_rate_wpm > normal_wpm_range[1]:
                rate_factor = normal_wpm_range[1] / self.speaking_rate_wpm
            factors.append(max(0.0, min(1.0, rate_factor)))

        return sum(factors) / len(factors) if factors else 0.0

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "text": self.text,
            "segment_id": self.segment_id,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "duration": self.duration,
            "mode": self.mode,
            "timestamp": self.timestamp.isoformat(),
            "overall_confidence": self.overall_confidence,
            "average_word_confidence": self.average_word_confidence,
            "acoustic_score": self.acoustic_score,
            "language_score": self.language_score,
            "word_count": self.word_count,
            "character_count": self.character_count,
            "speaking_rate_wpm": self.speaking_rate_wpm,
            "quality_score": self.calculate_quality_score(),
            "is_final": self.is_final,
            "has_speech": self.has_speech,
            "processing_time_ms": self.processing_time_ms,
            "model_version": self.model_version,
            "words": [w.to_dict() for w in self.words],
            "syllable_boundaries": [sb.to_dict() for sb in self.syllable_boundaries],
            "prosody": self.prosody.to_dict() if self.prosody else None,
            "alternatives": self.alternatives,
            "quality_flags": self.quality_flags,
        }

    def to_json(self) -> str:
        """Convert to JSON string for serialization."""
        return json.dumps(self.to_dict(), ensure_ascii=False, indent=None)

    def to_simple_result(self) -> Dict[str, Any]:
        """Convert to simple result format for basic use cases."""
        return {
            "text": self.text,
            "confidence": self.overall_confidence,
            "is_final": self.is_final,
            "start_time": self.start_time,
            "end_time": self.end_time,
            "word_count": self.word_count,
            "speaking_rate_wpm": self.speaking_rate_wpm,
        }


# Factory functions for creating recognition results
def create_simple_result(
        text: str,
        confidence: float,
        start_time: float,
        end_time: float,
        segment_id: str,
        mode: str = "general",
        is_final: bool = True
) -> RecognitionResult:
    """
    Create a simple recognition result without detailed timing.

    Args:
        text: Recognized text
        confidence: Overall confidence score
        start_time: Start time in seconds
        end_time: End time in seconds
        segment_id: Unique segment identifier
        mode: Recognition mode
        is_final: Whether this is a final result

    Returns:
        RecognitionResult instance
    """
    return RecognitionResult(
        text=text,
        segment_id=segment_id,
        start_time=start_time,
        end_time=end_time,
        mode=mode,
        overall_confidence=confidence,
        acoustic_score=confidence * 10 - 5,  # Rough conversion
        is_final=is_final
    )


def create_detailed_result(
        text: str,
        words: List[WordTiming],
        segment_id: str,
        start_time: float,
        end_time: float,
        mode: str,
        overall_confidence: float,
        acoustic_score: float,
        **kwargs
) -> RecognitionResult:
    """
    Create a detailed recognition result with word-level timing.

    Args:
        text: Recognized text
        words: List of word timing information
        segment_id: Unique segment identifier
        start_time: Start time in seconds
        end_time: End time in seconds
        mode: Recognition mode
        overall_confidence: Overall confidence score
        acoustic_score: Acoustic model score
        **kwargs: Additional optional fields

    Returns:
        RecognitionResult instance
    """
    return RecognitionResult(
        text=text,
        words=words,
        segment_id=segment_id,
        start_time=start_time,
        end_time=end_time,
        mode=mode,
        overall_confidence=overall_confidence,
        acoustic_score=acoustic_score,
        **kwargs
    )