FROM python:3.11-slim

# Install system dependencies
RUN apt-get update && apt-get install -y     gcc     g++     && rm -rf /var/lib/apt/lists/*

WORKDIR /app

# Copy requirements first for better caching
COPY requirements.txt .
RUN pip install -r requirements.txt

# Install vosk (this will work on Linux)
RUN pip install vosk==0.3.45

# Copy app code
COPY . .

# Set environment variables
ENV PYTHONPATH=/app
ENV LOG_LEVEL=DEBUG

CMD ["python", "-m", "app.main"]