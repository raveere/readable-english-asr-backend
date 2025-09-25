# System Architecture

## Overview

The Readable English ASR Backend follows a modular, service-oriented architecture designed for scalability, maintainability, and production reliability. The system is built on FastAPI with async processing throughout, ensuring high performance and concurrent request handling.

## Architecture Layers

### 1. Presentation Layer

#### FastAPI Application (`app/main.py`)
- **Purpose**: Application entry point with lifecycle management
- **Features**:
  - CORS configuration with environment-aware settings
  - Graceful startup and shutdown with proper resource cleanup
  - Comprehensive error handling with automatic service recovery
  - Development vs production configuration management

#### API Endpoints
- **REST API** (`app/api/rest.py`): HTTP endpoints for session management and batch processing
- **WebSocket API** (`app/api/websocket.py`): Real-time audio streaming and processing
- **Health API** (`app/api/health.py`): System monitoring and diagnostics

### 2. Business Logic Layer

#### Session Management (`app/services/session_manager.py`)
- **Purpose**: Manages speech recognition sessions with persistence
- **Features**:
  - Redis-backed session storage for crash recovery
  - Automatic session expiration and cleanup
  - Concurrent session limits and resource management
  - Session state tracking and progression

#### ASR Engine (`app/core/asr_engine.py`)
- **Purpose**: Core speech recognition processing
- **Features**:
  - Async audio processing to prevent blocking
  - Multiple recognition modes (decode, vocabulary, fluency)
  - Session-specific recognizer instances
  - Integration with Vosk speech recognition

#### Model Loader (`app/ml_models/model_loader.py`)
- **Purpose**: ML model lifecycle management
- **Features**:
  - Lazy loading of models to optimize startup time
  - Memory usage monitoring and limits
  - Model caching and cleanup
  - GPU/CPU resource management

### 3. Data Access Layer

#### Redis Service (`app/services/redis_service.py`)
- **Purpose**: Distributed caching and session persistence
- **Features**:
  - Connection pooling for optimal performance
  - Health monitoring with automatic reconnection
  - Async operations to prevent blocking
  - Comprehensive error handling and retry logic

#### Configuration System (`app/config.py`)
- **Purpose**: Environment-based configuration management
- **Features**:
  - Pydantic validation for type safety
  - Environment-specific settings (dev/staging/prod)
  - Nested configuration with validation
  - Runtime configuration access

### 4. Infrastructure Layer

#### Logging System (`app/utils/logger.py`)
- **Purpose**: Centralized logging with production features
- **Features**:
  - Structured logging with configurable formats
  - Log rotation and archival
  - Multiple log levels and filtering
  - File and console output options

#### Health Monitoring (`app/api/health.py`)
- **Purpose**: System health and diagnostics
- **Features**:
  - Service health checks (Redis, models, system resources)
  - Kubernetes-compatible probes (liveness/readiness)
  - Performance metrics collection
  - Detailed diagnostic information

## Component Interactions

### Session Creation Flow
```
Client Request → REST API → Session Manager → Redis Service
                     ↓
              Session Response ← Session Storage
```

### Real-time Audio Processing Flow
```
WebSocket Client → WebSocket Handler → Session Manager → ASR Engine
                                           ↓                ↓
                                    Session Update → Model Loader
                                           ↓                ↓
                                    Redis Service ← Speech Recognition
                                           ↓
                        WebSocket Response ← Recognition Results
```

### Health Check Flow
```
Health Endpoint → Health Checker → [System, Redis, Sessions, Models, ASR]
                       ↓
                 Aggregated Status → Response
```

## Data Models

### Session Model (`app/models/session.py`)
```python
Session
├── Core Identification (id, user_id)
├── Recognition Configuration (mode, expected_content)
├── State Management (state, timestamps, expiration)
├── Connection Information (type, client details)
├── Processing Status (progress, metrics)
├── Recognition Results (text, confidence, timing)
└── Error Handling (error_info, recovery status)
```

### Recognition Results (`app/models/recognition.py`)
```python
RecognitionResult
├── Text and Confidence
├── Word-level Timing
├── Phoneme Information
├── Syllable Boundaries
├── Prosodic Features (pitch, energy)
└── Quality Metrics
```

## Service Dependencies

### Startup Sequence
1. **Configuration Loading**: Environment variables and validation
2. **Logging Initialization**: Setup logging system
3. **Redis Service**: Database connection and health monitoring
4. **Session Manager**: Session management with Redis backend
5. **Model Loader**: ML model loading and caching
6. **ASR Engine**: Speech recognition system initialization
7. **Web Server**: FastAPI application startup

### Runtime Dependencies
- **Session Manager** depends on **Redis Service**
- **ASR Engine** depends on **Model Loader**
- **WebSocket Handler** depends on **Session Manager** and **ASR Engine**
- **Health System** monitors all services

## Scalability Considerations

### Horizontal Scaling
- **Stateless Application**: All session data stored in Redis
- **Load Balancer Compatible**: Health checks support traffic routing
- **WebSocket Considerations**: Sticky sessions or shared state required

### Performance Optimization
- **Connection Pooling**: Redis connections pooled and reused
- **Async Processing**: Non-blocking operations throughout
- **Resource Monitoring**: Memory and CPU usage tracking
- **Model Caching**: Efficient model loading and sharing

### Resource Management
- **Session Limits**: Configurable concurrent session limits
- **Memory Limits**: Model memory usage monitoring and limits
- **Cleanup Tasks**: Automatic resource cleanup and garbage collection
- **Health Monitoring**: Proactive resource usage monitoring

## Security Architecture

### Data Protection
- **Session Isolation**: Each session has separate recognizer instance
- **Input Validation**: Comprehensive request validation with Pydantic
- **Error Handling**: Sanitized error responses without sensitive data
- **CORS Configuration**: Environment-specific origin restrictions

### Resource Protection
- **Rate Limiting**: Request throttling capabilities
- **Resource Limits**: Configurable limits on sessions, file sizes, processing time
- **Health Checks**: Monitor for resource exhaustion
- **Graceful Degradation**: Proper handling of resource constraints

## Monitoring and Observability

### Health Monitoring
- **Liveness Probes**: Basic application responsiveness
- **Readiness Probes**: Service dependency health
- **Detailed Health**: Comprehensive system diagnostics
- **Metrics Endpoint**: Quantitative performance data

### Logging Strategy
- **Structured Logging**: JSON-formatted logs for parsing
- **Log Levels**: Appropriate logging levels for different events
- **Performance Logging**: Request timing and resource usage
- **Error Tracking**: Detailed error context and stack traces

### Metrics Collection
- **System Metrics**: CPU, memory, disk usage
- **Application Metrics**: Session counts, processing times
- **Service Metrics**: Redis performance, model usage
- **Business Metrics**: Recognition accuracy, user activity

## Extension Points

### Adding New Recognition Modes
1. Extend `RecognitionMode` enum
2. Add mode-specific processing in `ASREngine`
3. Update session validation
4. Add mode-specific configuration

### Adding New Model Types
1. Extend `ModelLoader` with new model type handlers
2. Add model-specific configuration
3. Update health checks
4. Add model-specific metrics

### Adding New Storage Backends
1. Create new service following `RedisService` pattern
2. Update `SessionManager` to use new backend
3. Add health checks for new backend
4. Update configuration system

This architecture provides a solid foundation for a production-ready speech recognition system with clear separation of concerns, comprehensive error handling, and built-in scalability features.