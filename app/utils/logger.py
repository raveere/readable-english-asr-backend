# app/utils/logger.py
"""
Comprehensive logging utilities with configuration-driven setup,
file rotation, and production-ready features.
"""

import logging
import logging.handlers
import sys
from pathlib import Path
from typing import Dict, Optional

# Avoid circular import by importing settings only when needed
_settings = None


def _get_settings():
    """Lazy import settings to avoid circular dependencies."""
    global _settings
    if _settings is None:
        from app.config import settings
        _settings = settings
    return _settings


class ColoredFormatter(logging.Formatter):
    """Custom formatter that adds colors to console output in development."""

    COLORS = {
        'DEBUG': '\033[36m',  # Cyan
        'INFO': '\033[32m',  # Green
        'WARNING': '\033[33m',  # Yellow
        'ERROR': '\033[31m',  # Red
        'CRITICAL': '\033[35m',  # Magenta
    }
    RESET = '\033[0m'

    def format(self, record: logging.LogRecord) -> str:
        """Format log record with colors for console output."""
        if record.levelname in self.COLORS:
            record.levelname = f"{self.COLORS[record.levelname]}{record.levelname}{self.RESET}"
        return super().format(record)


class LoggerManager:
    """Centralized logger management with configuration-driven setup."""

    _initialized: bool = False
    _loggers: Dict[str, logging.Logger] = {}
    _handlers: Dict[str, logging.Handler] = {}

    @classmethod
    def initialize(cls) -> None:
        """Initialize the logging system with configuration settings."""
        if cls._initialized:
            return

        settings = _get_settings()

        try:
            # Configure root logger
            root_logger = logging.getLogger()
            root_logger.setLevel(settings.log_level.value)

            # Clear any existing handlers to avoid duplicates
            root_logger.handlers.clear()

            # Setup console handler
            cls._setup_console_handler(settings)

            # Setup file handler if configured
            if settings.log_file:
                cls._setup_file_handler(settings)

            # Mark as initialized
            cls._initialized = True

            # Log successful initialization
            logger = cls.get_logger(__name__)
            logger.info(f"Logging system initialized - Level: {settings.log_level.value}")

        except Exception as e:
            # Fallback to basic logging if configuration fails
            cls._setup_fallback_logging()
            fallback_logger = logging.getLogger(__name__)
            fallback_logger.error(f"Failed to initialize logging system: {e}")
            fallback_logger.warning("Using fallback logging configuration")

    @classmethod
    def _setup_console_handler(cls, settings) -> None:
        """Setup console/stream handler with appropriate formatting."""
        if 'console' in cls._handlers:
            return

        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(settings.log_level.value)

        # Use colored formatter in development, plain in production
        if settings.debug and not settings.is_production:
            formatter = ColoredFormatter(settings.log_format)
        else:
            formatter = logging.Formatter(settings.log_format)

        console_handler.setFormatter(formatter)

        # Add to root logger
        logging.getLogger().addHandler(console_handler)
        cls._handlers['console'] = console_handler

    @classmethod
    def _setup_file_handler(cls, settings) -> None:
        """Setup file handler with rotation if configured."""
        if 'file' in cls._handlers:
            return

        try:
            # Ensure log directory exists
            log_file_path = Path(settings.log_file)
            log_file_path.parent.mkdir(parents=True, exist_ok=True)

            if settings.log_rotation:
                # Use rotating file handler
                file_handler = logging.handlers.RotatingFileHandler(
                    filename=str(log_file_path),
                    maxBytes=settings.log_max_size_mb * 1024 * 1024,  # Convert MB to bytes
                    backupCount=settings.log_backup_count,
                    encoding='utf-8'
                )
            else:
                # Use basic file handler
                file_handler = logging.FileHandler(
                    filename=str(log_file_path),
                    encoding='utf-8'
                )

            file_handler.setLevel(settings.log_level.value)
            file_formatter = logging.Formatter(settings.log_format)
            file_handler.setFormatter(file_formatter)

            # Add to root logger
            logging.getLogger().addHandler(file_handler)
            cls._handlers['file'] = file_handler

        except Exception as e:
            # Log error but don't fail initialization
            console_logger = logging.getLogger(__name__)
            console_logger.error(f"Failed to setup file logging: {e}")

    @classmethod
    def _setup_fallback_logging(cls) -> None:
        """Setup basic fallback logging if configuration fails."""
        root_logger = logging.getLogger()
        root_logger.setLevel(logging.INFO)

        # Clear any problematic handlers
        root_logger.handlers.clear()

        # Add basic console handler
        console_handler = logging.StreamHandler(sys.stdout)
        formatter = logging.Formatter('%(asctime)s - %(name)s - %(levelname)s - %(message)s')
        console_handler.setFormatter(formatter)
        root_logger.addHandler(console_handler)

        cls._handlers['console'] = console_handler
        cls._initialized = True

    @classmethod
    def get_logger(cls, name: str) -> logging.Logger:
        """
        Get a logger instance with the given name.

        Args:
            name: Logger name, typically __name__ of the calling module

        Returns:
            Configured logger instance
        """
        # Initialize logging system if not already done
        if not cls._initialized:
            cls.initialize()

        # Return cached logger if exists
        if name in cls._loggers:
            return cls._loggers[name]

        # Create new logger
        logger = logging.getLogger(name)

        # Store in cache
        cls._loggers[name] = logger

        return logger

    @classmethod
    def reconfigure(cls) -> None:
        """Reconfigure logging system (useful for config changes)."""
        cls._initialized = False
        cls._handlers.clear()
        cls._loggers.clear()

        # Clear root logger handlers
        logging.getLogger().handlers.clear()

        # Reinitialize
        cls.initialize()

    @classmethod
    def set_level(cls, level: str) -> None:
        """
        Dynamically change log level for all loggers.

        Args:
            level: New log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
        """
        try:
            log_level = getattr(logging, level.upper())

            # Update root logger
            logging.getLogger().setLevel(log_level)

            # Update all handlers
            for handler in cls._handlers.values():
                handler.setLevel(log_level)

            logger = cls.get_logger(__name__)
            logger.info(f"Log level changed to {level.upper()}")

        except AttributeError:
            logger = cls.get_logger(__name__)
            logger.error(f"Invalid log level: {level}")

    @classmethod
    def add_handler(cls, name: str, handler: logging.Handler) -> None:
        """
        Add a custom handler to the logging system.

        Args:
            name: Handler name for tracking
            handler: Configured logging handler
        """
        if name in cls._handlers:
            logger = cls.get_logger(__name__)
            logger.warning(f"Handler '{name}' already exists, replacing it")

        logging.getLogger().addHandler(handler)
        cls._handlers[name] = handler

    @classmethod
    def get_logger_info(cls) -> dict:
        """Get information about the current logging configuration."""
        settings = _get_settings()
        return {
            "initialized": cls._initialized,
            "log_level": settings.log_level.value if cls._initialized else "Unknown",
            "handlers": list(cls._handlers.keys()),
            "logger_count": len(cls._loggers),
            "log_file": str(settings.log_file) if settings.log_file else None,
            "rotation_enabled": settings.log_rotation,
        }


def setup_logger(name: str) -> logging.Logger:
    """
    Setup and return a logger instance (backwards compatibility function).

    Args:
        name: Logger name, typically __name__ of the calling module

    Returns:
        Configured logger instance
    """
    return LoggerManager.get_logger(name)


def get_logger(name: str) -> logging.Logger:
    """
    Get a logger instance (preferred function for new code).

    Args:
        name: Logger name, typically __name__ of the calling module

    Returns:
        Configured logger instance
    """
    return LoggerManager.get_logger(name)


def configure_logging() -> None:
    """Initialize the logging system (can be called multiple times safely)."""
    LoggerManager.initialize()


def reconfigure_logging() -> None:
    """Reconfigure the entire logging system with current settings."""
    LoggerManager.reconfigure()


def set_log_level(level: str) -> None:
    """
    Change the log level dynamically.

    Args:
        level: New log level (DEBUG, INFO, WARNING, ERROR, CRITICAL)
    """
    LoggerManager.set_level(level)


def add_custom_handler(name: str, handler: logging.Handler) -> None:
    """
    Add a custom logging handler.

    Args:
        name: Handler name for tracking
        handler: Configured logging handler
    """
    LoggerManager.add_handler(name, handler)


def get_logging_info() -> dict:
    """Get information about the current logging configuration."""
    return LoggerManager.get_logger_info()