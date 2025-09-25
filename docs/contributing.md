# Contributing Guide

## Welcome

Thank you for your interest in contributing to the Readable English ASR Backend! This guide provides everything you need to know to contribute effectively to the project.

## Code of Conduct

- Be respectful and inclusive in all interactions
- Focus on constructive feedback and collaboration
- Help maintain a welcoming environment for all contributors
- Follow professional communication standards

## Getting Started

### Development Environment Setup

1. **Fork the repository** on GitHub
2. **Clone your fork** locally:
   ```bash
   git clone https://github.com/yourusername/readable-english-asr-backend.git
   cd readable-english-asr-backend
   ```

3. **Set up development environment**:
   ```bash
   # Run setup script
   ./setup.sh
   
   # Or manual setup
   python3 -m venv venv
   source venv/bin/activate
   pip install -r requirements.txt
   pip install -r requirements-dev.txt  # Development dependencies
   ```

4. **Start Redis** for testing:
   ```bash
   redis-server
   ```

5. **Verify setup**:
   ```bash
   python3 -m app.main
   curl http://localhost:8000/health/
   ```

### Development Dependencies

Create `requirements-dev.txt` for development tools:
```txt
# Testing
pytest>=7.4.0
pytest-asyncio>=0.21.0
pytest-cov>=4.1.0
pytest-mock>=3.11.0

# Code quality
black>=23.0.0
flake8>=6.0.0
mypy>=1.5.0
isort>=5.12.0

# Documentation
mkdocs>=1.5.0
mkdocs-material>=9.0.0

# Pre-commit hooks
pre-commit>=3.4.0
```

## Development Workflow

### Branch Strategy

- **main**: Production-ready code
- **develop**: Integration branch for features
- **feature/**: New features (`feature/add-authentication`)
- **bugfix/**: Bug fixes (`bugfix/redis-connection-timeout`)
- **hotfix/**: Critical production fixes

### Commit Guidelines

Follow conventional commit format:
```
type(scope): description

[optional body]

[optional footer]
```

**Types:**
- `feat`: New feature
- `fix`: Bug fix
- `docs`: Documentation changes
- `style`: Code style changes (formatting, etc.)
- `refactor`: Code refactoring
- `test`: Adding or modifying tests
- `chore`: Maintenance tasks

**Examples:**
```bash
feat(api): add authentication middleware
fix(websocket): handle connection timeout gracefully
docs(readme): update installation instructions
test(sessions): add unit tests for session manager
```

### Pull Request Process

1. **Create feature branch**:
   ```bash
   git checkout -b feature/your-feature-name
   ```

2. **Make changes** following coding standards

3. **Test your changes**:
   ```bash
   # Run tests
   pytest
   
   # Check code quality
   black --check .
   flake8 .
   mypy app/
   ```

4. **Commit changes**:
   ```bash
   git add .
   git commit -m "feat(feature): add new functionality"
   ```

5. **Push to fork**:
   ```bash
   git push origin feature/your-feature-name
   ```

6. **Create Pull Request** on GitHub with:
   - Clear description of changes
   - Reference to related issues
   - Screenshots/examples if applicable

## Coding Standards

### Python Style Guide

We follow **PEP 8** with these specific guidelines:

#### Code Formatting
```python
# Use Black formatter
black app/

# Line length: 100 characters
# String quotes: Double quotes preferred
# Import organization: isort
```

#### Type Hints
Always use type hints for function parameters and return values:
```python
from typing import List, Optional, Dict, Any

async def process_audio(
    session: Session, 
    audio_data: bytes
) -> Optional[RecognitionResult]:
    """Process audio data and return recognition result."""
    pass
```

#### Docstrings
Use Google-style docstrings for all public functions and classes:
```python
async def create_session(
    mode: RecognitionMode,
    expected_content: List[str],
    user_id: Optional[str] = None
) -> Session:
    """Create a new ASR session.
    
    Args:
        mode: Recognition mode (decode, vocabulary, fluency)
        expected_content: List of expected words or phrases
        user_id: Optional user identifier
        
    Returns:
        Created session object
        
    Raises:
        SessionLimitExceededError: If session limit exceeded
        ValidationError: If invalid parameters provided
    """
    pass
```

#### Error Handling
Use specific exception types and proper error context:
```python
try:
    result = await process_audio(session, audio_data)
except AudioProcessingError as e:
    logger.error(f"Audio processing failed for session {session.id}: {e}")
    raise ASRError(f"Failed to process audio: {e}") from e
```

#### Async/Await Patterns
Always use async/await for I/O operations:
```python
# Good
async def load_model(model_path: Path) -> Any:
    loop = asyncio.get_event_loop()
    return await loop.run_in_executor(None, _load_model_sync, model_path)

# Avoid blocking operations in async functions
def _load_model_sync(model_path: Path) -> Any:
    # Synchronous model loading
    pass
```

### File Organization

```
app/
├── __init__.py
├── main.py                 # Application entry point
├── config.py               # Configuration management
├── api/                    # API layer
│   ├── __init__.py
│   ├── health.py           # Health endpoints
│   ├── rest.py             # REST API
│   └── websocket.py        # WebSocket handlers
├── core/                   # Business logic
│   ├── __init__.py
│   └── asr_engine.py       # ASR processing
├── models/                 # Data models
│   ├── __init__.py
│   ├── session.py          # Session models
│   └── recognition.py      # Recognition models
├── services/               # External services
│   ├── __init__.py
│   ├── redis_service.py    # Redis integration
│   └── session_manager.py  # Session management
├── ml_models/              # ML model management
│   ├── __init__.py
│   └── model_loader.py     # Model loading
└── utils/                  # Utilities
    ├── __init__.py
    └── logger.py           # Logging utilities
```

### Naming Conventions

- **Files**: snake_case (`session_manager.py`)
- **Classes**: PascalCase (`SessionManager`)
- **Functions/Variables**: snake_case (`create_session`)
- **Constants**: UPPER_SNAKE_CASE (`MAX_SESSIONS`)
- **Private methods**: Leading underscore (`_cleanup_resources`)

## Testing Guidelines

### Test Structure

```
tests/
├── __init__.py
├── conftest.py             # Pytest fixtures
├── unit/                   # Unit tests
│   ├── test_config.py
│   ├── test_session_manager.py
│   └── test_redis_service.py
├── integration/            # Integration tests
│   ├── test_api_endpoints.py
│   └── test_websocket_flow.py
└── fixtures/               # Test data
    ├── audio_samples/
    └── config_examples/
```

### Writing Tests

#### Unit Tests
```python
import pytest
from unittest.mock import AsyncMock, MagicMock
from app.services.session_manager import SessionManager
from app.models.session import Session, RecognitionMode

@pytest.fixture
async def session_manager():
    """Fixture for SessionManager with mocked dependencies."""
    # Setup test session manager
    pass

class TestSessionManager:
    """Test cases for SessionManager."""
    
    async def test_create_session_success(self, session_manager):
        """Test successful session creation."""
        # Arrange
        mode = RecognitionMode.DECODE
        content = ["hello", "world"]
        
        # Act
        session = await session_manager.create_session(mode, content)
        
        # Assert
        assert session.mode == mode
        assert session.expected_content.items == content
        assert session.state == SessionState.READY
    
    async def test_create_session_limit_exceeded(self, session_manager):
        """Test session creation when limit exceeded."""
        # Test implementation
        pass
```

#### Integration Tests
```python
import pytest
from fastapi.testclient import TestClient
from app.main import app

@pytest.fixture
def client():
    """Test client for API endpoints."""
    return TestClient(app)

class TestAPIEndpoints:
    """Integration tests for API endpoints."""
    
    def test_health_check(self, client):
        """Test health check endpoint."""
        response = client.get("/health/")
        assert response.status_code == 200
        assert response.json()["status"] == "healthy"
    
    def test_create_session_endpoint(self, client):
        """Test session creation via API."""
        payload = {
            "mode": "decode",
            "expected_content": ["test", "session"]
        }
        response = client.post("/api/v1/sessions", json=payload)
        assert response.status_code == 201
        assert "id" in response.json()
```

### Test Fixtures

```python
# conftest.py
import pytest
import asyncio
from app.config import Settings

@pytest.fixture(scope="session")
def event_loop():
    """Create event loop for async tests."""
    loop = asyncio.get_event_loop_policy().new_event_loop()
    yield loop
    loop.close()

@pytest.fixture
def test_settings():
    """Test configuration settings."""
    return Settings(
        environment="testing",
        debug=True,
        redis__host="localhost",
        redis__port=6379,
        redis__db=1  # Use different DB for tests
    )

@pytest.fixture
async def redis_client(test_settings):
    """Redis client for testing."""
    from app.services.redis_service import RedisService
    await RedisService.initialize()
    yield RedisService
    await RedisService.cleanup()
```

### Running Tests

```bash
# Run all tests
pytest

# Run with coverage
pytest --cov=app --cov-report=html

# Run specific test file
pytest tests/unit/test_session_manager.py

# Run with verbose output
pytest -v

# Run tests matching pattern
pytest -k "test_session"

# Run tests and stop on first failure
pytest -x
```

## Documentation

### Code Documentation

#### Docstring Guidelines
Use Google-style docstrings consistently:

```python
class SessionManager:
    """Manages ASR sessions with Redis persistence.
    
    The SessionManager provides session lifecycle management including
    creation, retrieval, updating, and cleanup. All sessions are persisted
    in Redis for crash recovery and distributed deployment support.
    
    Attributes:
        _active_sessions: Set of currently active session IDs
        _cleanup_task: Background task for session cleanup
    
    Example:
        >>> manager = SessionManager()
        >>> await manager.initialize()
        >>> session = await manager.create_session(mode, content)
    """
    
    async def create_session(
        self, 
        mode: RecognitionMode,
        expected_content: List[str],
        user_id: Optional[str] = None
    ) -> Session:
        """Create a new ASR session.
        
        Creates a session with the specified recognition mode and expected
        content. The session is automatically stored in Redis and added to
        the active sessions tracking.
        
        Args:
            mode: Recognition mode (decode, vocabulary, or fluency)
            expected_content: List of words/phrases expected to be recognized
            user_id: Optional user identifier for session tracking
            
        Returns:
            Session: Newly created session object with unique ID
            
        Raises:
            SessionLimitExceededError: When max concurrent sessions exceeded
            ValidationError: When invalid parameters provided
            
        Example:
            >>> session = await manager.create_session(
            ...     RecognitionMode.DECODE,
            ...     ["hello", "world"],
            ...     user_id="user123"
            ... )
        """
        pass
```

#### Inline Comments
Use inline comments sparingly for complex logic:

```python
# Calculate confidence based on expected vs actual words
matched_words = sum(1 for word in recognized_words 
                   if word.lower() in expected_words_lower)
confidence_adjustment = matched_words / len(recognized_words) if recognized_words else 0
final_confidence = base_confidence * (0.5 + 0.5 * confidence_adjustment)
```

### API Documentation

All API endpoints should have comprehensive documentation in the docstrings and OpenAPI schema:

```python
@router.post("/sessions", response_model=SessionResponse, status_code=201)
async def create_session_endpoint(request: SessionCreateRequest):
    """Create a new ASR session.
    
    Creates a new speech recognition session with the specified mode and
    expected content. The session will be ready to receive audio data
    via WebSocket or file uploads.
    
    - **mode**: Recognition mode - decode (word-level), vocabulary (phrase-level), 
      or fluency (paragraph-level)
    - **expected_content**: Array of words, phrases, or paragraphs that the user
      is expected to read
    - **user_id**: Optional identifier for tracking user sessions
    
    Returns the created session with a unique ID that can be used for
    subsequent API calls.
    """
    pass
```

## Feature Development

### Adding New Features

1. **Create feature branch**:
   ```bash
   git checkout -b feature/add-user-authentication
   ```

2. **Design considerations**:
   - How does this fit with existing architecture?
   - What configuration options are needed?
   - What are the performance implications?
   - How will this be tested?

3. **Implementation steps**:
   - Add configuration options to `config.py`
   - Create/modify data models in `models/`
   - Implement business logic in `core/` or `services/`
   - Add API endpoints in `api/`
   - Add comprehensive tests
   - Update documentation

4. **Example: Adding Authentication**:
   ```python
   # config.py - Add auth settings
   class SecurityConfig(BaseModel):
       jwt_secret_key: SecretStr
       jwt_algorithm: str = "HS256"
       jwt_expiration_hours: int = 24
   
   # models/auth.py - Authentication models
   class User(BaseModel):
       id: str
       username: str
       email: str
   
   class TokenData(BaseModel):
       access_token: str
       token_type: str = "bearer"
   
   # services/auth_service.py - Authentication logic
   class AuthService:
       async def authenticate_user(self, username: str, password: str) -> User:
           pass
       
       def create_access_token(self, user_id: str) -> str:
           pass
   
   # api/auth.py - Authentication endpoints
   @router.post("/login", response_model=TokenData)
   async def login(credentials: UserCredentials):
       pass
   ```

### Extending Existing Components

#### Adding New Recognition Modes

1. **Update enum**:
   ```python
   # models/session.py
   class RecognitionMode(str, Enum):
       DECODE = "decode"
       VOCABULARY = "vocabulary"
       FLUENCY = "fluency"
       PRONUNCIATION = "pronunciation"  # New mode
   ```

2. **Add processing logic**:
   ```python
   # core/asr_engine.py
   def _process_pronunciation_mode(self, session: Session, text: str, confidence: float):
       """Process text for pronunciation assessment mode."""
       # Implementation for pronunciation analysis
       pass
   ```

3. **Update configuration**:
   ```python
   # config.py
   class ProcessingConfig(BaseModel):
       pronunciation_threshold: float = Field(default=0.8, description="Pronunciation accuracy threshold")
   ```

## Quality Assurance

### Pre-commit Hooks

Set up pre-commit hooks to ensure code quality:

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/psf/black
    rev: 23.9.1
    hooks:
      - id: black
        language_version: python3.11

  - repo: https://github.com/pycqa/flake8
    rev: 6.1.0
    hooks:
      - id: flake8
        args: [--max-line-length=100]

  - repo: https://github.com/pycqa/isort
    rev: 5.12.0
    hooks:
      - id: isort

  - repo: https://github.com/pre-commit/mirrors-mypy
    rev: v1.5.1
    hooks:
      - id: mypy
        additional_dependencies: [types-all]
```

Install and use:
```bash
pip install pre-commit
pre-commit install
pre-commit run --all-files
```

### Code Review Checklist

**Before submitting PR:**
- [ ] Code follows style guidelines (Black, flake8, mypy pass)
- [ ] All tests pass and coverage is maintained
- [ ] Documentation is updated
- [ ] No hardcoded values (use configuration)
- [ ] Error handling is comprehensive
- [ ] Logging is appropriate
- [ ] Performance impact considered
- [ ] Security implications reviewed

**Reviewer checklist:**
- [ ] Code is readable and maintainable
- [ ] Architecture decisions are sound
- [ ] Tests cover edge cases
- [ ] Documentation is clear and complete
- [ ] No security vulnerabilities introduced
- [ ] Performance implications acceptable

### Continuous Integration

Example GitHub Actions workflow:

```yaml
# .github/workflows/ci.yml
name: CI

on: [push, pull_request]

jobs:
  test:
    runs-on: ubuntu-latest
    
    services:
      redis:
        image: redis:7
        options: >-
          --health-cmd "redis-cli ping"
          --health-interval 10s
          --health-timeout 5s
          --health-retries 5
        ports:
          - 6379:6379

    steps:
    - uses: actions/checkout@v3
    
    - name: Set up Python
      uses: actions/setup-python@v4
      with:
        python-version: '3.11'
        
    - name: Install dependencies
      run: |
        pip install -r requirements.txt
        pip install -r requirements-dev.txt
        
    - name: Run linting
      run: |
        black --check .
        flake8 .
        mypy app/
        
    - name: Run tests
      run: |
        pytest --cov=app --cov-report=xml
        
    - name: Upload coverage
      uses: codecov/codecov-action@v3
```

## Release Process

### Versioning

We follow [Semantic Versioning](https://semver.org/):
- **MAJOR**: Breaking changes
- **MINOR**: New features (backward compatible)
- **PATCH**: Bug fixes (backward compatible)

### Release Checklist

1. **Update version** in `app/config.py`
2. **Update CHANGELOG.md** with release notes
3. **Run full test suite**
4. **Create release tag**:
   ```bash
   git tag -a v1.2.0 -m "Release version 1.2.0"
   git push origin v1.2.0
   ```
5. **Create GitHub release** with notes
6. **Deploy to staging** for validation
7. **Deploy to production**

## Getting Help

### Resources

- **Documentation**: Check `/docs` folder and inline docstrings
- **Issues**: Search existing GitHub issues before creating new ones
- **Discussions**: Use GitHub Discussions for questions and ideas
- **Code Review**: Ask for help in PR comments

### Communication

- Be specific about the problem you're trying to solve
- Include relevant code snippets and error messages
- Provide context about your environment and setup
- Be patient and respectful in all interactions

### Reporting Bugs

Use this template for bug reports:

```markdown
**Bug Description**
Clear description of the bug

**Steps to Reproduce**
1. Step one
2. Step two
3. Expected vs actual result

**Environment**
- Python version:
- OS:
- Redis version:
- Application version:

**Logs**
Relevant log messages or error traces
```

## Recognition

Contributors are recognized in:
- CONTRIBUTORS.md file
- Release notes for significant contributions
- GitHub contributor graphs
- Special mentions for major features

Thank you for contributing to the Readable English ASR Backend!