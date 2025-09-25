# app/ml_models/model_loader.py
"""
Production-ready ML model management with loading, caching, resource management,
and comprehensive model lifecycle handling for Speech-to-Text functionality.
"""

import asyncio
import gc
import hashlib
import os
import sys
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple, Union
import psutil

from app.config import settings
from app.utils.logger import get_logger

logger = get_logger(__name__)


class ModelLoadError(Exception):
    """Raised when model loading fails."""
    pass


class ModelNotFoundError(ModelLoadError):
    """Raised when a model file is not found."""
    pass


class InsufficientResourcesError(ModelLoadError):
    """Raised when insufficient resources for model loading."""
    pass


class ModelInfo:
    """Information about a loaded model."""

    def __init__(
            self,
            name: str,
            model_type: str,
            file_path: Path,
            size_mb: float,
            checksum: str,
            loaded_at: datetime,
            gpu_memory_mb: Optional[float] = None,
            cpu_memory_mb: Optional[float] = None,
    ):
        self.name = name
        self.model_type = model_type
        self.file_path = file_path
        self.size_mb = size_mb
        self.checksum = checksum
        self.loaded_at = loaded_at
        self.gpu_memory_mb = gpu_memory_mb
        self.cpu_memory_mb = cpu_memory_mb
        self.last_used = loaded_at
        self.usage_count = 0

    def to_dict(self) -> Dict[str, Any]:
        """Convert to dictionary for serialization."""
        return {
            "name": self.name,
            "model_type": self.model_type,
            "file_path": str(self.file_path),
            "size_mb": self.size_mb,
            "checksum": self.checksum,
            "loaded_at": self.loaded_at.isoformat(),
            "last_used": self.last_used.isoformat(),
            "usage_count": self.usage_count,
            "gpu_memory_mb": self.gpu_memory_mb,
            "cpu_memory_mb": self.cpu_memory_mb,
        }


class ModelLoader:
    """
    Production-ready ML model management with caching, resource monitoring,
    and comprehensive model lifecycle handling.
    """

    # Class-level model storage
    _loaded_models: Dict[str, Any] = {}
    _model_info: Dict[str, ModelInfo] = {}
    _is_initialized: bool = False
    _gpu_available: bool = False
    _total_memory_mb: float = 0
    _used_memory_mb: float = 0

    # Supported model types and their expected file extensions
    SUPPORTED_MODEL_TYPES = {
        "acoustic": [".pt", ".pth", ".onnx", ".tflite"],
        "language": [".pt", ".pth", ".bin", ".safetensors"],
        "lexicon": [".txt", ".json", ".pkl"],
        "tokenizer": [".json", ".model", ".vocab"],
    }

    @classmethod
    async def load_all_models(cls) -> None:
        """
        Load all required models for the ASR system.

        Raises:
            ModelLoadError: If critical models fail to load
        """
        if cls._is_initialized:
            logger.warning("Models already loaded")
            return

        try:
            logger.info("Starting model loading process...")

            # Initialize system resources
            await cls._initialize_system()

            # Validate model directories
            cls._validate_model_directories()

            # Load models in order of priority
            await cls._load_core_models()

            # Verify all critical models are loaded
            cls._verify_critical_models()

            cls._is_initialized = True

            # Log loading summary
            cls._log_loading_summary()

        except Exception as e:
            logger.error(f"Failed to load models: {e}")
            await cls._cleanup_partial_load()
            raise ModelLoadError(f"Model loading failed: {e}") from e

    @classmethod
    async def _initialize_system(cls) -> None:
        """Initialize system resources and check capabilities."""
        logger.info("Initializing model loading system...")

        # Check GPU availability
        cls._gpu_available = cls._check_gpu_availability()
        if cls._gpu_available and settings.models.enable_gpu:
            logger.info("GPU acceleration enabled")
        else:
            logger.info("Using CPU-only mode")

        # Get system memory info
        memory_info = psutil.virtual_memory()
        cls._total_memory_mb = memory_info.total / (1024 * 1024)

        logger.info(f"System memory: {cls._total_memory_mb:.0f} MB total")

        # Check if we have enough memory
        if cls._total_memory_mb < settings.models.max_model_memory_mb:
            logger.warning(
                f"Available memory ({cls._total_memory_mb:.0f} MB) is less than "
                f"configured max model memory ({settings.models.max_model_memory_mb} MB)"
            )

    @classmethod
    def _check_gpu_availability(cls) -> bool:
        """Check if GPU is available for model inference."""
        try:
            # Try to import and check PyTorch CUDA
            import torch
            return torch.cuda.is_available()
        except ImportError:
            try:
                # Try to check TensorFlow GPU
                import tensorflow as tf
                return len(tf.config.experimental.list_physical_devices('GPU')) > 0
            except ImportError:
                logger.debug("No GPU framework available")
                return False

    @classmethod
    def _validate_model_directories(cls) -> None:
        """Validate that model directories exist and are accessible."""
        directories = [
            ("Model directory", settings.models.model_dir),
            ("Lexicon directory", settings.models.lexicon_dir),
        ]

        for dir_name, dir_path in directories:
            if not dir_path.exists():
                raise ModelNotFoundError(f"{dir_name} not found: {dir_path}")

            if not dir_path.is_dir():
                raise ModelLoadError(f"{dir_name} is not a directory: {dir_path}")

            if not os.access(dir_path, os.R_OK):
                raise ModelLoadError(f"{dir_name} is not readable: {dir_path}")

            logger.debug(f"Validated {dir_name}: {dir_path}")

    @classmethod
    async def _load_core_models(cls) -> None:
        """Load core models required for ASR functionality."""
        # Define core models to load (this would be customized based on your specific models)
        core_models = [
            ("acoustic_model", "acoustic"),
            ("language_model", "language"),
            ("lexicon", "lexicon"),
            ("tokenizer", "tokenizer"),
        ]

        for model_name, model_type in core_models:
            try:
                await cls._load_model(model_name, model_type)
            except ModelNotFoundError:
                logger.warning(f"Optional model not found: {model_name}")
            except Exception as e:
                logger.error(f"Failed to load {model_name}: {e}")
                # Decide if this model is critical
                if model_type in ["acoustic", "language"]:
                    raise ModelLoadError(f"Critical model failed to load: {model_name}")

    @classmethod
    async def _load_model(cls, model_name: str, model_type: str) -> Any:
        """
        Load a specific model by name and type.

        Args:
            model_name: Name of the model to load
            model_type: Type of model (acoustic, language, lexicon, tokenizer)

        Returns:
            Loaded model object

        Raises:
            ModelNotFoundError: If model file not found
            ModelLoadError: If model loading fails
        """
        if model_name in cls._loaded_models:
            logger.debug(f"Model already loaded: {model_name}")
            return cls._loaded_models[model_name]

        logger.info(f"Loading {model_type} model: {model_name}")

        try:
            # Find model file
            model_file = cls._find_model_file(model_name, model_type)

            # Check memory requirements
            await cls._check_memory_requirements(model_file)

            # Load model based on type
            model = await cls._load_model_file(model_file, model_type)

            # Create model info
            model_info = cls._create_model_info(model_name, model_type, model_file, model)

            # Store model and info
            cls._loaded_models[model_name] = model
            cls._model_info[model_name] = model_info

            logger.info(f"Successfully loaded {model_name} ({model_info.size_mb:.1f} MB)")
            return model

        except Exception as e:
            logger.error(f"Failed to load model {model_name}: {e}")
            raise

    @classmethod
    def _find_model_file(cls, model_name: str, model_type: str) -> Path:
        """Find model file in the appropriate directory."""
        base_dir = settings.models.model_dir if model_type != "lexicon" else settings.models.lexicon_dir
        extensions = cls.SUPPORTED_MODEL_TYPES.get(model_type, [])

        # Try different file patterns
        patterns = [
            f"{model_name}",
            f"{model_name}.*",
            f"*{model_name}*",
        ]

        for pattern in patterns:
            for ext in extensions + [""]:  # Include no extension
                if ext and not pattern.endswith(ext):
                    search_pattern = f"{pattern.rstrip('*')}{ext}"
                else:
                    search_pattern = pattern

                matching_files = list(base_dir.glob(search_pattern))
                if matching_files:
                    model_file = matching_files[0]  # Take first match
                    logger.debug(f"Found model file: {model_file}")
                    return model_file

        raise ModelNotFoundError(f"Model file not found for {model_name} in {base_dir}")

    @classmethod
    async def _check_memory_requirements(cls, model_file: Path) -> None:
        """Check if we have enough memory to load the model."""
        file_size_mb = model_file.stat().st_size / (1024 * 1024)

        # Estimate memory usage (model size + overhead)
        estimated_memory_mb = file_size_mb * 2  # Conservative estimate

        current_memory_usage = psutil.virtual_memory().percent
        available_memory_mb = cls._total_memory_mb * (100 - current_memory_usage) / 100

        if estimated_memory_mb > available_memory_mb:
            raise InsufficientResourcesError(
                f"Insufficient memory to load model. Required: {estimated_memory_mb:.1f} MB, "
                f"Available: {available_memory_mb:.1f} MB"
            )

        if cls._used_memory_mb + estimated_memory_mb > settings.models.max_model_memory_mb:
            raise InsufficientResourcesError(
                f"Model memory limit exceeded. Current: {cls._used_memory_mb:.1f} MB, "
                f"Required: {estimated_memory_mb:.1f} MB, "
                f"Limit: {settings.models.max_model_memory_mb} MB"
            )

    @classmethod
    async def _load_model_file(cls, model_file: Path, model_type: str) -> Any:
        """Load model from file based on its type and extension."""
        file_extension = model_file.suffix.lower()

        # This is a placeholder implementation - you would implement actual model loading
        # based on your specific ML framework (PyTorch, TensorFlow, ONNX, etc.)

        if file_extension in [".pt", ".pth"]:
            return await cls._load_pytorch_model(model_file)
        elif file_extension == ".onnx":
            return await cls._load_onnx_model(model_file)
        elif file_extension in [".json", ".txt"]:
            return await cls._load_text_model(model_file)
        elif file_extension in [".pkl", ".pickle"]:
            return await cls._load_pickle_model(model_file)
        else:
            # Generic file loading
            return await cls._load_generic_model(model_file)

    @classmethod
    async def _load_pytorch_model(cls, model_file: Path) -> Any:
        """Load PyTorch model (placeholder implementation)."""
        try:
            # This would use actual PyTorch loading
            logger.debug(f"Loading PyTorch model: {model_file}")
            # import torch
            # model = torch.load(model_file, map_location='cpu')
            # if cls._gpu_available and settings.models.enable_gpu:
            #     model = model.cuda()
            # return model

            # Placeholder: simulate model loading
            await asyncio.sleep(0.1)  # Simulate loading time
            return {"type": "pytorch", "file": str(model_file), "loaded": True}
        except Exception as e:
            raise ModelLoadError(f"Failed to load PyTorch model: {e}")

    @classmethod
    async def _load_onnx_model(cls, model_file: Path) -> Any:
        """Load ONNX model (placeholder implementation)."""
        try:
            logger.debug(f"Loading ONNX model: {model_file}")
            # This would use ONNX Runtime
            # import onnxruntime as ort
            # providers = ['CUDAExecutionProvider', 'CPUExecutionProvider'] if cls._gpu_available else ['CPUExecutionProvider']
            # session = ort.InferenceSession(str(model_file), providers=providers)
            # return session

            # Placeholder
            await asyncio.sleep(0.1)
            return {"type": "onnx", "file": str(model_file), "loaded": True}
        except Exception as e:
            raise ModelLoadError(f"Failed to load ONNX model: {e}")

    @classmethod
    async def _load_text_model(cls, model_file: Path) -> Any:
        """Load text-based model (lexicon, vocab, etc.)."""
        try:
            logger.debug(f"Loading text model: {model_file}")

            # Run file I/O in thread pool to avoid blocking
            loop = asyncio.get_event_loop()
            content = await loop.run_in_executor(
                None, lambda: model_file.read_text(encoding='utf-8')
            )

            if model_file.suffix == ".json":
                import json
                return json.loads(content)
            else:
                return content.splitlines()

        except Exception as e:
            raise ModelLoadError(f"Failed to load text model: {e}")

    @classmethod
    async def _load_pickle_model(cls, model_file: Path) -> Any:
        """Load pickled model."""
        try:
            import pickle
            logger.debug(f"Loading pickle model: {model_file}")

            loop = asyncio.get_event_loop()
            model = await loop.run_in_executor(
                None, lambda: pickle.load(open(model_file, 'rb'))
            )
            return model
        except Exception as e:
            raise ModelLoadError(f"Failed to load pickle model: {e}")

    @classmethod
    async def _load_generic_model(cls, model_file: Path) -> Any:
        """Load generic model file."""
        logger.debug(f"Loading generic model: {model_file}")
        # Placeholder for other model types
        return {"type": "generic", "file": str(model_file), "loaded": True}

    @classmethod
    def _create_model_info(cls, model_name: str, model_type: str, model_file: Path, model: Any) -> ModelInfo:
        """Create model information object."""
        file_size_mb = model_file.stat().st_size / (1024 * 1024)

        # Calculate file checksum for integrity verification
        checksum = cls._calculate_file_checksum(model_file)

        # Estimate memory usage (placeholder)
        cpu_memory_mb = file_size_mb * 1.5  # Conservative estimate
        gpu_memory_mb = file_size_mb if cls._gpu_available and settings.models.enable_gpu else None

        cls._used_memory_mb += cpu_memory_mb

        return ModelInfo(
            name=model_name,
            model_type=model_type,
            file_path=model_file,
            size_mb=file_size_mb,
            checksum=checksum,
            loaded_at=datetime.utcnow(),
            cpu_memory_mb=cpu_memory_mb,
            gpu_memory_mb=gpu_memory_mb,
        )

    @classmethod
    def _calculate_file_checksum(cls, file_path: Path) -> str:
        """Calculate SHA256 checksum of file."""
        sha256_hash = hashlib.sha256()
        with open(file_path, "rb") as f:
            for chunk in iter(lambda: f.read(4096), b""):
                sha256_hash.update(chunk)
        return sha256_hash.hexdigest()[:16]  # First 16 chars for brevity

    @classmethod
    def _verify_critical_models(cls) -> None:
        """Verify that all critical models are loaded."""
        # For development, make all models optional
        # In production, you can make specific models critical
        critical_models = []  # Empty for now - no critical models required

        missing_models = []
        for model_name in critical_models:
            if model_name not in cls._loaded_models:
                missing_models.append(model_name)

        if missing_models:
            raise ModelLoadError(f"Critical models missing: {missing_models}")

    @classmethod
    def _log_loading_summary(cls) -> None:
        """Log summary of loaded models."""
        total_models = len(cls._loaded_models)
        total_size_mb = sum(info.size_mb for info in cls._model_info.values())

        logger.info(
            f"Model loading completed: {total_models} models loaded, "
            f"{total_size_mb:.1f} MB total, {cls._used_memory_mb:.1f} MB memory used"
        )

        for model_name, info in cls._model_info.items():
            logger.debug(f"  {model_name}: {info.model_type} ({info.size_mb:.1f} MB)")

    @classmethod
    async def _cleanup_partial_load(cls) -> None:
        """Clean up any partially loaded models."""
        logger.info("Cleaning up partially loaded models...")
        await cls.unload_all_models()

    @classmethod
    async def get_model(cls, model_name: str) -> Any:
        """
        Get a loaded model by name.

        Args:
            model_name: Name of the model

        Returns:
            Loaded model object

        Raises:
            ModelNotFoundError: If model not loaded
        """
        if not cls._is_initialized:
            raise ModelLoadError("Models not initialized. Call load_all_models() first.")

        if model_name not in cls._loaded_models:
            raise ModelNotFoundError(f"Model not loaded: {model_name}")

        # Update usage statistics
        if model_name in cls._model_info:
            cls._model_info[model_name].last_used = datetime.utcnow()
            cls._model_info[model_name].usage_count += 1

        return cls._loaded_models[model_name]

    @classmethod
    async def unload_model(cls, model_name: str) -> bool:
        """
        Unload a specific model to free memory.

        Args:
            model_name: Name of the model to unload

        Returns:
            True if model was unloaded
        """
        if model_name not in cls._loaded_models:
            logger.warning(f"Model not loaded: {model_name}")
            return False

        try:
            # Remove model references
            del cls._loaded_models[model_name]

            if model_name in cls._model_info:
                cls._used_memory_mb -= cls._model_info[model_name].cpu_memory_mb or 0
                del cls._model_info[model_name]

            # Force garbage collection
            gc.collect()

            logger.info(f"Unloaded model: {model_name}")
            return True

        except Exception as e:
            logger.error(f"Failed to unload model {model_name}: {e}")
            return False

    @classmethod
    async def unload_all_models(cls) -> None:
        """Unload all models and clean up resources."""
        logger.info("Unloading all models...")

        model_names = list(cls._loaded_models.keys())
        for model_name in model_names:
            await cls.unload_model(model_name)

        cls._loaded_models.clear()
        cls._model_info.clear()
        cls._used_memory_mb = 0
        cls._is_initialized = False

        # Force garbage collection
        gc.collect()

        logger.info("All models unloaded")

    @classmethod
    def get_loaded_models(cls) -> List[str]:
        """Get list of loaded model names."""
        return list(cls._loaded_models.keys())

    @classmethod
    def get_model_info(cls, model_name: str) -> Optional[Dict[str, Any]]:
        """Get information about a loaded model."""
        if model_name in cls._model_info:
            return cls._model_info[model_name].to_dict()
        return None

    @classmethod
    def get_system_status(cls) -> Dict[str, Any]:
        """Get current system status and resource usage."""
        memory_info = psutil.virtual_memory()

        return {
            "initialized": cls._is_initialized,
            "gpu_available": cls._gpu_available,
            "gpu_enabled": settings.models.enable_gpu,
            "loaded_models": len(cls._loaded_models),
            "total_model_memory_mb": cls._used_memory_mb,
            "max_model_memory_mb": settings.models.max_model_memory_mb,
            "system_memory_total_mb": cls._total_memory_mb,
            "system_memory_used_percent": memory_info.percent,
            "models": {name: info.to_dict() for name, info in cls._model_info.items()},
        }