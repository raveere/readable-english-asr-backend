# Readable English ASR Backend

A production-ready Speech-to-Text (STT) application built with FastAPI, featuring real-time WebSocket processing, comprehensive session management, and multi-modal speech recognition capabilities.

## Overview

This application provides a robust backend for speech recognition with support for different recognition modes (decode, vocabulary, fluency), real-time audio processing via WebSockets, and a comprehensive REST API for integration with various client applications.

## Features

### Core Capabilities
- **Real-time Speech Recognition**: WebSocket-based streaming audio processing
- **Multiple Recognition Modes**: Decode, vocabulary, and fluency analysis
- **REST API**: Complete HTTP API for session management and batch processing
- **Session Management**: Redis-backed persistent sessions with automatic cleanup
- **Health Monitoring**: Comprehensive health checks and system metrics
- **Multi-format Audio Support**: WAV, MP3, FLAC, OGG audio processing

### Production Features
- **Async Processing**: Non-blocking audio processing with proper resource management
- **Configurable Settings**: Environment-based configuration with validation
- **Comprehensive Logging**: Structured logging with rotation and multiple levels
- **Error Handling**: Graceful error handling with detailed error responses
- **Resource Monitoring**: System resource tracking and limits
- **Scalable Architecture**: Designed for horizontal scaling and high availability

## System Architecture

### Component Overview

```
┌─────────────────┐    ┌─────────────────┐    ┌─────────────────┐
│   Client Apps   │    │  WebSocket      │    │   REST API      │
│                 │    │  Handlers       │    │  Endpoints      │
└─────────────────┘    └─────────────────┘    └─────────────────┘
         │                       │                       │
         └───────────────────────┼───────────────────────┘
                                 │
                    ┌─────────────────┐
                    │   FastAPI App   │
                    │   (main.py)     │
                    └─────────────────┘
                                 │
                ┌────────────────┼────────────────┐
                │                │                │
       ┌─────────────┐  ┌─────────────┐  ┌─────────────┐
       │ Session     │  │   ASR       │  │   Model     │
       │ Manager     │  │  Engine     │  │  Loader     │
       └─────────────┘  └─────────────┘  └─────────────┘
                │
       ┌─────────────┐
       │   Redis     │
       │  Service    │
       └─────────────┘
```

### Key Components

- **FastAPI Application**: Main web framework with lifecycle management
- **WebSocket Handler**: Real-time audio streaming and processing
- **REST API**: HTTP endpoints for session and audio management
- **Session Manager**: Redis-backed session persistence and lifecycle management
- **ASR Engine**: Speech recognition processing with Vosk integration
- **Model Loader**: ML model management with caching and resource monitoring
- **Redis Service**: Distributed caching and session storage
- **Health System**: Comprehensive monitoring and diagnostics

## Installation

### Prerequisites

- Python 3.8+ (tested with Python 3.9-3.13)
- Redis server
- Git

### Quick Setup

1. **Clone the repository**
   ```bash
   git clone <repository-url>
   cd readable-english-asr-backend
   ```

2. **Run the setup script**
   ```bash
   chmod +x setup.sh
   ./setup.sh
   ```

3. **Start Redis** (if not already running)
   ```bash
   # macOS with Homebrew
   brew services start redis
   
   # Ubuntu/Debian
   sudo systemctl start redis-server
   
   # Manual start
   redis-server
   ```

4. **Start the application**
   ```bash
   source venv/bin/activate
   python3 -m app.main
   ```

### Manual Installation

If the setup script fails, install manually:

```bash
# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Create directories
mkdir -p models resources/models resources/lexicon logs

# Create configuration
cp .env.example .env
# Edit .env with your settings

# Start the application
python3 -m app.main
```

## Configuration

### Environment Variables

The application uses environment-based configuration. Copy `.env.example` to `.env` and modify as needed:

```bash
# Application Settings
ENVIRONMENT=development
DEBUG=true
HOST=127.0.0.1
PORT=8000
WORKERS=1

# Redis Configuration
REDIS__HOST=localhost
REDIS__PORT=6379
REDIS__DB=0
REDIS__PASSWORD=

# Audio Processing
AUDIO__SAMPLE_RATE=16000
AUDIO__MAX_AUDIO_DURATION=300
AUDIO__MAX_FILE_SIZE_MB=100

# Model Paths
MODELS__MODEL_DIR=resources/models
MODELS__LEXICON_DIR=resources/lexicon
MODELS__ENABLE_GPU=false

# Logging
LOG_LEVEL=INFO
LOG_FILE=
LOG_ROTATION=true
```

### Model Setup

For full ASR functionality, download and configure models:

```bash
# Download Vosk model
cd models
wget https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip
unzip vosk-model-small-en-us-0.15.zip
cd ..
```

## Usage

### Starting the Application

```bash
# Activate virtual environment
source venv/bin/activate

# Start with default settings
python3 -m app.main

# Start with custom host/port
uvicorn app.main:app --host 0.0.0.0 --port 8080
```

### Health Checks

```bash
# Basic health check
curl http://localhost:8000/health/

# Detailed health information
curl http://localhost:8000/health/detailed

# System metrics
curl http://localhost:8000/health/metrics
```

### REST API Usage

#### Create a Session

```bash
curl -X POST http://localhost:8000/api/v1/sessions \
  -H "Content-Type: application/json" \
  -d '{
    "mode": "decode",
    "expected_content": ["hello", "world", "test"],
    "user_id": "user123"
  }'
```

#### Upload Audio for Processing

```bash
curl -X POST http://localhost:8000/api/v1/sessions/{session_id}/process \
  -F "audio_file=@audio.wav" \
  -F "is_final=true"
```

#### Batch Process Audio

```bash
curl -X POST http://localhost:8000/api/v1/process-batch \
  -F "audio_file=@audio.wav" \
  -F 'request_data={"mode":"vocabulary","expected_content":["test","audio"]}'
```

### WebSocket Usage

Connect to `ws://localhost:8000/ws/asr` for real-time processing:

```javascript
const ws = new WebSocket('ws://localhost:8000/ws/asr');

// Send configuration
ws.send(JSON.stringify({
  mode: 'decode',
  expected_content: ['hello', 'world'],
  user_id: 'user123'
}));

// Send audio data
ws.send(audioData); // Binary audio data

// Send control messages
ws.send(JSON.stringify({
  type: 'end_utterance'
}));
```

### API Documentation

Visit `http://localhost:8000/docs` for interactive API documentation (Swagger UI).

## Development

### Project Structure

```
readable-english-asr-backend/
├── app/
│   ├── __init__.py
│   ├── main.py                 # FastAPI application entry point
│   ├── config.py              # Configuration management
│   ├── api/
│   │   ├── health.py          # Health check endpoints
│   │   ├── rest.py            # REST API endpoints
│   │   └── websocket.py       # WebSocket handlers
│   ├── core/
│   │   └── asr_engine.py      # Speech recognition engine
│   ├── models/
│   │   ├── session.py         # Session data models
│   │   └── recognition.py     # Recognition result models
│   ├── services/
│   │   ├── redis_service.py   # Redis integration
│   │   └── session_manager.py # Session management
│   ├── ml_models/
│   │   └── model_loader.py    # ML model management
│   └── utils/
│       └── logger.py          # Logging utilities
├── models/                    # Model files directory
├── resources/
│   ├── models/               # ML model files
│   └── lexicon/              # Lexicon files
├── requirements.txt          # Python dependencies
├── setup.sh                 # Setup script
├── .env.example             # Environment configuration template
└── README.md               # This file
```

### Code Style

The project follows Python best practices:

- **PEP 8**: Code formatting and style
- **Type Hints**: Comprehensive type annotations
- **Docstrings**: PEP 257 style documentation
- **Async/Await**: Modern Python async patterns
- **Error Handling**: Comprehensive exception handling

### Adding New Features

1. **New API Endpoints**: Add to `app/api/rest.py`
2. **WebSocket Features**: Extend `app/api/websocket.py`
3. **Data Models**: Create in `app/models/`
4. **Services**: Add to `app/services/`
5. **Configuration**: Extend `app/config.py`

### Testing

```bash
# Install development dependencies
pip install pytest pytest-asyncio pytest-cov

# Run tests (when test files are created)
pytest

# Run with coverage
pytest --cov=app
```

## Troubleshooting

### Common Issues

#### Redis Connection Failed
```
Error: Redis connection test failed: Connection refused
```
**Solution**: Start Redis server
```bash
# macOS
brew services start redis

# Linux
sudo systemctl start redis-server
```

#### Port Already in Use
```
Error: [Errno 48] Address already in use
```
**Solution**: Change port in `.env` or kill existing process
```bash
# Find process using port 8000
lsof -i :8000

# Kill process
kill -9 <PID>
```

#### Module Import Errors
```
ModuleNotFoundError: No module named 'app'
```
**Solution**: Ensure virtual environment is activated
```bash
source venv/bin/activate
```

#### Model Loading Errors
```
Error: Model file not found
```
**Solution**: Download required models or disable model validation in development

### Performance Issues

- **High Memory Usage**: Reduce `MODELS__BATCH_SIZE` and `PROCESSING__MAX_CONCURRENT_SESSIONS`
- **Slow Response**: Check Redis connection and system resources
- **Audio Processing Delays**: Ensure sufficient CPU resources and consider GPU acceleration

### Logging and Debugging

Enable debug logging:
```bash
# In .env file
DEBUG=true
LOG_LEVEL=DEBUG
```

Check logs:
```bash
# Console logs (default)
python3 -m app.main

# File logging
echo "LOG_FILE=logs/app.log" >> .env
python3 -m app.main
```

## Contributing

1. Fork the repository
2. Create a feature branch
3. Follow the existing code style and patterns
4. Add tests for new functionality
5. Update documentation
6. Submit a pull request

## License

[Your chosen license]

## Support

For issues and questions:
- Check the troubleshooting section
- Review the logs for detailed error information
- Ensure all dependencies are properly installed
- Verify Redis is running and accessible

## Changelog

### Version 1.0.0
- Initial production release
- Complete FastAPI application with async processing
- Redis-backed session management
- WebSocket and REST API support
- Comprehensive health monitoring
- Production-ready error handling and logging