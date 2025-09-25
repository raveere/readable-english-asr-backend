# API Documentation

## Overview

The Readable English ASR Backend provides both REST and WebSocket APIs for speech recognition. The REST API is suitable for batch processing and session management, while the WebSocket API enables real-time audio streaming and processing.

## Base URL

- **Development**: `http://localhost:8000`
- **Production**: `https://your-domain.com`

## Authentication

Currently, the API does not require authentication. This can be extended with JWT tokens or API keys as needed.

## REST API Endpoints

### Health and Status

#### GET /health/
Basic health check endpoint.

**Response:**
```json
{
  "status": "healthy",
  "timestamp": "2025-09-06T06:12:07.646710",
  "version": "1.0.0",
  "environment": "development",
  "uptime_seconds": 44.75,
  "checks": {
    "system": { "status": "healthy", "message": "System resources normal" },
    "redis": { "status": "healthy", "message": "Redis operations normal" },
    "session_manager": { "status": "healthy", "message": "SessionManager operational" }
  }
}
```

#### GET /health/detailed
Comprehensive health check with full diagnostics.

#### GET /health/liveness
Kubernetes liveness probe endpoint.

#### GET /health/readiness
Kubernetes readiness probe endpoint.

#### GET /health/metrics
System metrics for monitoring.

### API Status

#### GET /api/v1/status
Get API status and configuration.

**Response:**
```json
{
  "status": "ready",
  "timestamp": 1757139152.81489,
  "version": "1.0.0",
  "environment": "development",
  "services": {
    "session_manager": {
      "initialized": true,
      "active_sessions": 0,
      "max_sessions": 100
    },
    "supported_audio_formats": ["wav", "mp3", "flac", "ogg"],
    "max_audio_duration": 300,
    "sample_rate": 16000
  }
}
```

### Session Management

#### POST /api/v1/sessions
Create a new ASR session.

**Request Body:**
```json
{
  "mode": "decode",
  "expected_content": ["hello", "world", "test"],
  "user_id": "user123",
  "metadata": {
    "client_version": "1.0.0",
    "session_type": "practice"
  }
}
```

**Parameters:**
- `mode` (required): Recognition mode - "decode", "vocabulary", or "fluency"
- `expected_content` (required): Array of expected words/phrases
- `user_id` (optional): User identifier
- `metadata` (optional): Additional session metadata

**Response (201 Created):**
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "mode": "decode",
  "state": "ready",
  "created_at": "2025-09-06T06:12:07.646710",
  "last_activity": "2025-09-06T06:12:07.646710",
  "expires_at": "2025-09-06T06:13:07.646710",
  "progress_percentage": 0.0,
  "expected_content_count": 3,
  "current_item_index": 0,
  "results_count": 0,
  "error": null
}
```

#### GET /api/v1/sessions/{session_id}
Get session information.

**Response:**
```json
{
  "id": "550e8400-e29b-41d4-a716-446655440000",
  "mode": "decode",
  "state": "processing",
  "created_at": "2025-09-06T06:12:07.646710",
  "last_activity": "2025-09-06T06:12:30.123456",
  "expires_at": "2025-09-06T06:13:07.646710",
  "progress_percentage": 33.3,
  "expected_content_count": 3,
  "current_item_index": 1,
  "results_count": 2,
  "error": null
}
```

#### PUT /api/v1/sessions/{session_id}
Update session configuration.

**Request Body:**
```json
{
  "metadata": {
    "difficulty_level": "advanced"
  },
  "current_index": 2
}
```

#### DELETE /api/v1/sessions/{session_id}
Delete a session (204 No Content).

#### GET /api/v1/sessions
List active sessions (admin endpoint).

**Query Parameters:**
- `limit` (optional): Number of sessions to return (default: 10, max: 100)
- `offset` (optional): Offset for pagination (default: 0)

**Response:**
```json
{
  "sessions": [
    "550e8400-e29b-41d4-a716-446655440000",
    "550e8400-e29b-41d4-a716-446655440001"
  ],
  "total": 2,
  "limit": 10,
  "offset": 0
}
```

### Audio Processing

#### POST /api/v1/sessions/{session_id}/process
Process audio file for a specific session.

**Content-Type:** `multipart/form-data`

**Form Data:**
- `audio_file` (required): Audio file (WAV, MP3, FLAC, OGG)
- `is_final` (optional): Whether this is the final audio chunk (default: false)

**Example:**
```bash
curl -X POST http://localhost:8000/api/v1/sessions/{session_id}/process \
  -F "audio_file=@recording.wav" \
  -F "is_final=true"
```

**Response:**
```json
{
  "text": "hello world",
  "confidence": 0.95,
  "is_final": true,
  "timestamp": 1757139200.123,
  "chunk_index": 0,
  "word_timings": [
    {
      "word": "hello",
      "start": 0.0,
      "end": 0.5,
      "conf": 0.98
    },
    {
      "word": "world", 
      "start": 0.6,
      "end": 1.0,
      "conf": 0.92
    }
  ],
  "session_progress": 33.3
}
```

#### POST /api/v1/process-batch
Process audio file in batch mode (creates temporary session).

**Content-Type:** `multipart/form-data`

**Form Data:**
- `audio_file` (required): Audio file
- `request_data` (required): JSON string with batch configuration

**Example:**
```bash
curl -X POST http://localhost:8000/api/v1/process-batch \
  -F "audio_file=@recording.wav" \
  -F 'request_data={"mode":"vocabulary","expected_content":["test","recognition"],"user_id":"batch_user"}'
```

**Response:**
```json
{
  "session_id": "550e8400-e29b-41d4-a716-446655440000",
  "results": [
    {
      "text": "test recognition",
      "confidence": 0.92,
      "is_final": true,
      "timestamp": 1757139200.123,
      "chunk_index": 0,
      "session_progress": 100.0
    }
  ],
  "overall_confidence": 0.92,
  "processing_time_seconds": 1.23,
  "session_summary": {
    "id": "550e8400-e29b-41d4-a716-446655440000",
    "mode": "vocabulary",
    "state": "completed",
    "progress_percentage": 100.0
  }
}
```

### Results

#### GET /api/v1/sessions/{session_id}/results
Get recognition results for a session.

**Query Parameters:**
- `limit` (optional): Number of results to return (default: 100, max: 1000)
- `offset` (optional): Offset for pagination (default: 0)

**Response:**
```json
{
  "session_id": "550e8400-e29b-41d4-a716-446655440000",
  "results": [
    {
      "text": "hello",
      "confidence": 0.98,
      "start_time_ms": 0,
      "end_time_ms": 500,
      "is_final": true,
      "chunk_index": 0
    },
    {
      "text": "world",
      "confidence": 0.92,
      "start_time_ms": 600,
      "end_time_ms": 1000,
      "is_final": true,
      "chunk_index": 1
    }
  ],
  "total_results": 2,
  "limit": 100,
  "offset": 0,
  "session_progress": 66.7
}
```

## WebSocket API

### Connection

Connect to: `ws://localhost:8000/ws/asr`

### Message Protocol

#### Session Configuration (First Message)

Send session configuration as the first message:

```json
{
  "mode": "decode",
  "expected_content": ["hello", "world", "test"],
  "user_id": "user123",
  "metadata": {
    "client_version": "1.0.0"
  }
}
```

**Response:**
```json
{
  "type": "session_created",
  "session_id": "550e8400-e29b-41d4-a716-446655440000",
  "mode": "decode",
  "status": "ready",
  "expected_content_count": 3,
  "config": {
    "sample_rate": 16000,
    "chunk_duration_ms": 100,
    "max_audio_duration": 300
  }
}
```

#### Audio Data

Send raw audio data as binary messages:

```javascript
// Example: Send audio chunk
const audioData = new ArrayBuffer(1024); // Your audio data
ws.send(audioData);
```

#### Control Messages

Send control messages as JSON:

```json
{
  "type": "end_utterance"
}
```

```json
{
  "type": "pause_processing"
}
```

```json
{
  "type": "resume_processing"
}
```

```json
{
  "type": "heartbeat",
  "data": {
    "timestamp": 1757139200.123
  }
}
```

### Server Messages

#### Recognition Results

```json
{
  "type": "partial_result",
  "result": {
    "text": "hello wor",
    "confidence": 0.85,
    "is_final": false,
    "chunk_index": 0
  },
  "session_progress": 33.3
}
```

```json
{
  "type": "final_result",
  "result": {
    "text": "hello world",
    "confidence": 0.95,
    "is_final": true,
    "chunk_index": 0
  },
  "session_progress": 66.7
}
```

#### Processing Status

```json
{
  "type": "processing_status",
  "status": "next_item",
  "current_item": "test",
  "progress": 66.7
}
```

```json
{
  "type": "processing_status",
  "status": "completed",
  "progress": 100.0
}
```

#### Error Messages

```json
{
  "type": "session_error",
  "error": {
    "code": "audio_processing_failed",
    "message": "Audio chunk too large",
    "timestamp": 1757139200.123
  }
}
```

#### Heartbeat Response

```json
{
  "type": "heartbeat_ack",
  "timestamp": 1757139200.456,
  "client_timestamp": 1757139200.123
}
```

## Error Responses

### HTTP Status Codes

- `200 OK`: Successful request
- `201 Created`: Resource created successfully
- `204 No Content`: Successful deletion
- `400 Bad Request`: Invalid request data
- `404 Not Found`: Resource not found
- `413 Payload Too Large`: File too large
- `429 Too Many Requests`: Rate limit exceeded
- `500 Internal Server Error`: Server error
- `503 Service Unavailable`: Service unhealthy

### Error Response Format

```json
{
  "error": "validation_error",
  "message": "Invalid audio format. Supported formats: wav, mp3, flac, ogg",
  "details": {
    "field": "audio_format",
    "provided": "avi",
    "supported": ["wav", "mp3", "flac", "ogg"]
  },
  "timestamp": 1757139200.123
}
```

## Rate Limiting

Current rate limits (configurable):
- 60 requests per minute per IP
- 10 concurrent WebSocket connections per IP
- 100MB max file size
- 300 seconds max audio duration

## Client Examples

### JavaScript WebSocket Client

```javascript
class ASRClient {
  constructor(serverUrl) {
    this.serverUrl = serverUrl;
    this.ws = null;
    this.sessionId = null;
  }

  async connect() {
    this.ws = new WebSocket(this.serverUrl);
    
    this.ws.onopen = () => {
      console.log('Connected to ASR server');
    };
    
    this.ws.onmessage = (event) => {
      if (typeof event.data === 'string') {
        const message = JSON.parse(event.data);
        this.handleMessage(message);
      }
    };
    
    this.ws.onerror = (error) => {
      console.error('WebSocket error:', error);
    };
    
    this.ws.onclose = () => {
      console.log('Disconnected from ASR server');
    };
  }

  createSession(mode, expectedContent, userId = null) {
    const config = {
      mode: mode,
      expected_content: expectedContent,
      user_id: userId
    };
    this.ws.send(JSON.stringify(config));
  }

  sendAudio(audioData) {
    if (this.ws && this.ws.readyState === WebSocket.OPEN) {
      this.ws.send(audioData);
    }
  }

  endUtterance() {
    this.ws.send(JSON.stringify({ type: 'end_utterance' }));
  }

  handleMessage(message) {
    switch (message.type) {
      case 'session_created':
        this.sessionId = message.session_id;
        console.log('Session created:', this.sessionId);
        break;
      case 'partial_result':
        console.log('Partial result:', message.result.text);
        break;
      case 'final_result':
        console.log('Final result:', message.result.text);
        break;
      case 'session_error':
        console.error('Session error:', message.error);
        break;
    }
  }
}

// Usage
const client = new ASRClient('ws://localhost:8000/ws/asr');
await client.connect();
client.createSession('decode', ['hello', 'world'], 'user123');
```

### Python REST Client

```python
import requests
import json

class ASRRestClient:
    def __init__(self, base_url):
        self.base_url = base_url
        self.session_id = None

    def create_session(self, mode, expected_content, user_id=None):
        url = f"{self.base_url}/api/v1/sessions"
        data = {
            "mode": mode,
            "expected_content": expected_content,
            "user_id": user_id
        }
        response = requests.post(url, json=data)
        response.raise_for_status()
        session = response.json()
        self.session_id = session["id"]
        return session

    def process_audio(self, audio_file_path, is_final=True):
        url = f"{self.base_url}/api/v1/sessions/{self.session_id}/process"
        with open(audio_file_path, 'rb') as f:
            files = {'audio_file': f}
            data = {'is_final': is_final}
            response = requests.post(url, files=files, data=data)
        response.raise_for_status()
        return response.json()

    def get_results(self):
        url = f"{self.base_url}/api/v1/sessions/{self.session_id}/results"
        response = requests.get(url)
        response.raise_for_status()
        return response.json()

# Usage
client = ASRRestClient('http://localhost:8000')
session = client.create_session('decode', ['hello', 'world'])
result = client.process_audio('audio.wav')
print(f"Recognition result: {result['text']}")
```

This API documentation provides comprehensive coverage of all endpoints with examples and error handling patterns.