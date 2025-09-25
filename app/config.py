# app/config.py
"""
Application configuration management with environment-based settings,
validation, and security-focused defaults.
"""

import os
from enum import Enum
from pathlib import Path
from typing import List, Optional

from pydantic import (
    BaseModel,
    Field,
    SecretStr,
    computed_field,
    field_validator,
    model_validator,
)
from pydantic_settings import BaseSettings, SettingsConfigDict


class LogLevel(str, Enum):
    """Available logging levels."""
    DEBUG = "DEBUG"
    INFO = "INFO"
    WARNING = "WARNING"
    ERROR = "ERROR"
    CRITICAL = "CRITICAL"


class Environment(str, Enum):
    """Application deployment environments."""
    DEVELOPMENT = "development"
    STAGING = "staging"
    PRODUCTION = "production"
    TESTING = "testing"


class RedisConfig(BaseModel):
    """Redis connection configuration."""

    @staticmethod
    def _get_redis_host():
        redis_url = os.getenv('REDIS_URL')
        if redis_url and redis_url.startswith('redis://'):
            url_part = redis_url.replace('redis://', '')
            if '/' in url_part:
                host_port, _ = url_part.split('/', 1)
            else:
                host_port = url_part
            if ':' in host_port:
                host, _ = host_port.split(':')
                return host
            return host_port
        return "localhost"

    @staticmethod
    def _get_redis_port():
        redis_url = os.getenv('REDIS_URL')
        if redis_url and redis_url.startswith('redis://'):
            url_part = redis_url.replace('redis://', '')
            if '/' in url_part:
                host_port, _ = url_part.split('/', 1)
            else:
                host_port = url_part
            if ':' in host_port:
                _, port = host_port.split(':')
                return int(port)
        return 6379

    host: str = Field(default_factory=_get_redis_host, description="Redis server host")
    port: int = Field(default_factory=_get_redis_port, description="Redis server port")
    db: int = Field(default=0, ge=0, le=15, description="Redis database number")
    password: Optional[SecretStr] = Field(default=None, description="Redis password")
    socket_timeout: float = Field(default=5.0, gt=0, description="Socket timeout in seconds")
    socket_connect_timeout: float = Field(default=5.0, gt=0, description="Connection timeout")
    connection_pool_max_connections: int = Field(default=50, gt=0, description="Max pool connections")
    retry_on_timeout: bool = Field(default=True, description="Retry on timeout")
    health_check_interval: int = Field(default=30, gt=0, description="Health check interval in seconds")


class ModelConfig(BaseModel):
    """ML model configuration."""
    model_dir: Path = Field(default=Path("resources/models"), description="Model files directory")
    lexicon_dir: Path = Field(default=Path("resources/lexicon"), description="Lexicon files directory")
    enable_gpu: bool = Field(default=False, description="Enable GPU acceleration")  # Safer default
    batch_size: int = Field(default=8, gt=0, le=128, description="Processing batch size")
    max_model_memory_mb: int = Field(default=2048, gt=0, description="Max model memory in MB")

    @field_validator("model_dir", "lexicon_dir")
    @classmethod
    def validate_directory_path(cls, v: Path) -> Path:
        """Ensure directory paths are absolute and create if they don't exist."""
        absolute_path = v.resolve()
        absolute_path.mkdir(parents=True, exist_ok=True)
        return absolute_path


class AudioConfig(BaseModel):
    """Audio processing configuration."""
    sample_rate: int = Field(default=16000, gt=0, description="Audio sample rate in Hz")
    chunk_duration_ms: int = Field(default=100, gt=0, le=1000, description="Audio chunk duration in ms")
    max_audio_duration: int = Field(default=300, gt=0, le=3600, description="Max audio duration in seconds")
    supported_formats: List[str] = Field(
        default=["wav", "mp3", "flac", "ogg"],
        description="Supported audio formats"
    )
    max_file_size_mb: int = Field(default=100, gt=0, description="Max audio file size in MB")

    @field_validator("supported_formats")
    @classmethod
    def validate_formats(cls, v: List[str]) -> List[str]:
        """Ensure audio formats are lowercase."""
        return [fmt.lower().strip() for fmt in v if fmt.strip()]


class ProcessingConfig(BaseModel):
    """Speech processing configuration."""
    decode_beam_size: int = Field(default=5, gt=0, le=50, description="Beam search size for decoding")
    vocabulary_context_window: int = Field(default=5, gt=0, description="Vocabulary context window size")
    fluency_context_window: int = Field(default=20, gt=0, description="Fluency context window size")
    confidence_threshold: float = Field(default=0.7, ge=0.0, le=1.0, description="Minimum confidence threshold")
    enable_post_processing: bool = Field(default=True, description="Enable post-processing")
    max_concurrent_sessions: int = Field(default=100, gt=0, description="Max concurrent processing sessions")


class SecurityConfig(BaseModel):
    """Security and CORS configuration."""
    cors_origins: List[str] = Field(default_factory=list, description="Allowed CORS origins")
    allowed_hosts: List[str] = Field(default=["*"], description="Allowed host headers")
    rate_limit_per_minute: int = Field(default=60, gt=0, description="API rate limit per minute")
    max_request_size_mb: int = Field(default=50, gt=0, description="Max request size in MB")

    @field_validator("cors_origins")
    @classmethod
    def validate_cors_origins(cls, v: List[str]) -> List[str]:
        """Validate CORS origins format."""
        validated = []
        for origin in v:
            origin = origin.strip()
            if origin and not origin.startswith(("http://", "https://")) and origin != "*":
                raise ValueError(f"Invalid CORS origin format: {origin}")
            validated.append(origin)
        return validated


class ProcessingConfig(BaseModel):
    """Speech processing configuration."""
    # Existing fields (keep these)
    decode_beam_size: int = Field(default=5, gt=0, le=50, description="Beam search size for decoding")
    vocabulary_context_window: int = Field(default=5, gt=0, description="Vocabulary context window size")
    fluency_context_window: int = Field(default=20, gt=0, description="Fluency context window size")
    confidence_threshold: float = Field(default=0.7, ge=0.0, le=1.0, description="Minimum confidence threshold")
    enable_post_processing: bool = Field(default=True, description="Enable post-processing")
    max_concurrent_sessions: int = Field(default=100, gt=0, description="Max concurrent processing sessions")

    # NEW: N-best alternatives configuration
    max_alternatives: int = Field(default=5, gt=0, le=20, description="Maximum alternatives to generate")
    high_confidence_threshold: float = Field(default=0.8, ge=0.0, le=1.0, description="High confidence threshold")
    min_vocab_threshold: float = Field(default=0.9, ge=0.0, le=1.0, description="Minimum vocabulary match threshold")

    # NEW: Vocabulary matching configuration
    fuzzy_matching_threshold: float = Field(default=0.8, ge=0.0, le=1.0, description="Fuzzy matching threshold")
    enable_phonetic_matching: bool = Field(default=True, description="Enable phonetic matching fallback")
    vocab_cache_size: int = Field(default=1000, gt=0, description="Vocabulary cache size")
    vocab_cache_ttl: int = Field(default=3600, gt=0, description="Vocabulary cache TTL in seconds")

    # NEW: Performance tuning
    asr_confidence_weight: float = Field(default=0.6, ge=0.0, le=1.0,
                                         description="Weight for ASR confidence vs vocabulary score")


class Settings(BaseSettings):
    """Main application settings with comprehensive configuration management."""

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        env_nested_delimiter="__",
        case_sensitive=False,
        extra="ignore",  # Ignore unknown environment variables
    )

    # Environment and application info
    environment: Environment = Field(default=Environment.DEVELOPMENT, description="Deployment environment")
    app_name: str = Field(default="Readable English ASR", description="Application name")
    app_version: str = Field(default="1.0.0", description="Application version")
    debug: bool = Field(default=False, description="Enable debug mode")

    # Server configuration
    host: str = Field(default="0.0.0.1", description="Server host")  # More secure default
    port: int = Field(default=8000, ge=1, le=65535, description="Server port")
    workers: int = Field(default=1, gt=0, le=32, description="Number of worker processes")

    # WebSocket configuration
    ws_heartbeat_interval: int = Field(default=30, gt=0, description="WebSocket heartbeat interval")
    ws_max_message_size: int = Field(
        default=10 * 1024 * 1024,  # 10MB
        gt=0,
        description="Max WebSocket message size in bytes"
    )
    ws_connection_timeout: int = Field(default=60, gt=0, description="WebSocket connection timeout")

    # Logging configuration
    log_level: LogLevel = Field(default=LogLevel.INFO, description="Logging level")
    log_format: str = Field(
        default="%(asctime)s - %(name)s - %(levelname)s - %(message)s",
        description="Log message format"
    )
    log_file: Optional[Path] = Field(default=None, description="Log file path")
    log_rotation: bool = Field(default=True, description="Enable log rotation")
    log_max_size_mb: int = Field(default=100, gt=0, description="Max log file size in MB")
    log_backup_count: int = Field(default=5, ge=0, description="Number of log backup files")

    # Service configurations
    redis: RedisConfig = Field(default_factory=RedisConfig, description="Redis configuration")
    models: ModelConfig = Field(default_factory=ModelConfig, description="Model configuration")
    audio: AudioConfig = Field(default_factory=AudioConfig, description="Audio configuration")
    processing: ProcessingConfig = Field(default_factory=ProcessingConfig, description="Processing configuration")
    security: SecurityConfig = Field(default_factory=SecurityConfig, description="Security configuration")

    @computed_field
    @property
    def is_production(self) -> bool:
        """Check if running in production environment."""
        return self.environment == Environment.PRODUCTION

    @computed_field
    @property
    def cors_origins(self) -> str:
        """Get CORS origins as comma-separated string for compatibility."""
        return ",".join(self.security.cors_origins)

    @computed_field
    @property
    def allowed_hosts(self) -> str:
        """Get allowed hosts as comma-separated string for compatibility."""
        return ",".join(self.security.allowed_hosts)

    # Legacy properties for backwards compatibility
    @computed_field
    @property
    def redis_host(self) -> str:
        """Legacy redis host access."""
        return self.redis.host

    @computed_field
    @property
    def redis_port(self) -> int:
        """Legacy redis port access."""
        return self.redis.port

    @computed_field
    @property
    def redis_db(self) -> int:
        """Legacy redis db access."""
        return self.redis.db

    @computed_field
    @property
    def redis_password(self) -> Optional[str]:
        """Legacy redis password access."""
        return self.redis.password.get_secret_value() if self.redis.password else None

    @computed_field
    @property
    def model_dir(self) -> Path:
        """Legacy model directory access."""
        return self.models.model_dir

    @computed_field
    @property
    def lexicon_dir(self) -> Path:
        """Legacy lexicon directory access."""
        return self.models.lexicon_dir

    @computed_field
    @property
    def sample_rate(self) -> int:
        """Legacy sample rate access."""
        return self.audio.sample_rate

    @computed_field
    @property
    def chunk_duration_ms(self) -> int:
        """Legacy chunk duration access."""
        return self.audio.chunk_duration_ms

    @computed_field
    @property
    def max_audio_duration(self) -> int:
        """Legacy max audio duration access."""
        return self.audio.max_audio_duration

    @computed_field
    @property
    def enable_gpu(self) -> bool:
        """Legacy enable GPU access."""
        return self.models.enable_gpu

    @computed_field
    @property
    def batch_size(self) -> int:
        """Legacy batch size access."""
        return self.models.batch_size

    @computed_field
    @property
    def decode_beam_size(self) -> int:
        """Legacy decode beam size access."""
        return self.processing.decode_beam_size

    @computed_field
    @property
    def vocabulary_context_window(self) -> int:
        """Legacy vocabulary context window access."""
        return self.processing.vocabulary_context_window

    @computed_field
    @property
    def fluency_context_window(self) -> int:
        """Legacy fluency context window access."""
        return self.processing.fluency_context_window

    @model_validator(mode="after")
    def validate_environment_specific_settings(self) -> "Settings":
        """Apply environment-specific validation and defaults."""
        if self.is_production:
            # Production-specific validations
            if self.debug:
                raise ValueError("Debug mode cannot be enabled in production")
            if self.host == "0.0.0.0":
                raise ValueError("Binding to 0.0.0.0 is not recommended for production")
            if "*" in self.security.cors_origins:
                raise ValueError("Wildcard CORS origins not allowed in production")

        # Set environment-appropriate defaults
        if self.environment == Environment.DEVELOPMENT:
            if not self.security.cors_origins:
                self.security.cors_origins = [
                    "http://localhost:3000",
                    "http://localhost:3001",
                    "http://127.0.0.1:3000",
                ]

        return self

    def get_redis_url(self) -> str:
        """Get Redis connection URL."""
        return self.redis.url

    def get_log_config(self) -> dict:
        """Get logging configuration dictionary."""
        return {
            "level": self.log_level.value,
            "format": self.log_format,
            "filename": str(self.log_file) if self.log_file else None,
            "rotation": self.log_rotation,
            "max_size_mb": self.log_max_size_mb,
            "backup_count": self.log_backup_count,
        }


# Global settings instance
settings = Settings()