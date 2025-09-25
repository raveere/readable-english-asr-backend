# Deployment Guide

## Overview

This guide covers deploying the Readable English ASR Backend in various environments, from local development to production cloud deployments.

## Prerequisites

- Python 3.8+
- Redis server
- Docker (for containerized deployments)
- Git

## Local Development Deployment

### Quick Start

```bash
# Clone repository
git clone <repository-url>
cd readable-english-asr-backend

# Run setup script
chmod +x setup.sh
./setup.sh

# Start Redis
redis-server

# Start application
source venv/bin/activate
python3 -m app.main
```

### Manual Setup

```bash
# Create virtual environment
python3 -m venv venv
source venv/bin/activate

# Install dependencies
pip install -r requirements.txt

# Create directories
mkdir -p models resources/{models,lexicon} logs

# Configure environment
cp .env.example .env
# Edit .env with your settings

# Start application
python3 -m app.main
```

## Docker Deployment

### Dockerfile

```dockerfile
FROM python:3.11-slim

# Set working directory
WORKDIR /app

# Install system dependencies
RUN apt-get update && apt-get install -y \
    wget \
    unzip \
    && rm -rf /var/lib/apt/lists/*

# Copy requirements and install Python dependencies
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# Copy application code
COPY app/ ./app/
COPY .env.example .env

# Create directories
RUN mkdir -p models resources/models resources/lexicon logs

# Download Vosk model (optional)
# RUN cd models && \
#     wget https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip && \
#     unzip vosk-model-small-en-us-0.15.zip

# Expose port
EXPOSE 8000

# Health check
HEALTHCHECK --interval=30s --timeout=10s --start-period=5s --retries=3 \
    CMD curl -f http://localhost:8000/health/ || exit 1

# Run application
CMD ["python", "-m", "app.main"]
```

### Docker Compose

```yaml
version: '3.8'

services:
  redis:
    image: redis:7-alpine
    restart: unless-stopped
    ports:
      - "6379:6379"
    volumes:
      - redis_data:/data
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 10s
      timeout: 5s
      retries: 5

  asr-backend:
    build: .
    restart: unless-stopped
    ports:
      - "8000:8000"
    environment:
      - REDIS__HOST=redis
      - REDIS__PORT=6379
      - HOST=0.0.0.0
      - PORT=8000
      - ENVIRONMENT=production
      - DEBUG=false
    depends_on:
      redis:
        condition: service_healthy
    healthcheck:
      test: ["CMD", "curl", "-f", "http://localhost:8000/health/"]
      interval: 30s
      timeout: 10s
      retries: 3
    volumes:
      - ./models:/app/models
      - ./logs:/app/logs

volumes:
  redis_data:
```

### Build and Run

```bash
# Build and start services
docker-compose up -d

# View logs
docker-compose logs -f asr-backend

# Scale application (if needed)
docker-compose up -d --scale asr-backend=3

# Stop services
docker-compose down
```

## Production Deployment

### Environment Configuration

Create production environment file:

```bash
# .env.production
ENVIRONMENT=production
DEBUG=false
HOST=0.0.0.0
PORT=8000
WORKERS=4

# Redis Configuration
REDIS__HOST=your-redis-host
REDIS__PORT=6379
REDIS__PASSWORD=your-redis-password

# Security
SECURITY__CORS_ORIGINS=https://your-domain.com,https://api.your-domain.com
SECURITY__ALLOWED_HOSTS=your-domain.com,api.your-domain.com

# Logging
LOG_LEVEL=INFO
LOG_FILE=/var/log/asr/app.log
LOG_ROTATION=true
LOG_MAX_SIZE_MB=100

# Performance
PROCESSING__MAX_CONCURRENT_SESSIONS=200
MODELS__BATCH_SIZE=16
```

### Systemd Service

Create `/etc/systemd/system/asr-backend.service`:

```ini
[Unit]
Description=Readable English ASR Backend
After=network.target redis.service
Requires=redis.service

[Service]
Type=exec
User=asr
Group=asr
WorkingDirectory=/opt/asr-backend
Environment=PATH=/opt/asr-backend/venv/bin
EnvironmentFile=/opt/asr-backend/.env.production
ExecStart=/opt/asr-backend/venv/bin/python -m app.main
ExecReload=/bin/kill -HUP $MAINPID
KillMode=mixed
TimeoutStopSec=5
PrivateTmp=true
Restart=on-failure
RestartSec=5s

[Install]
WantedBy=multi-user.target
```

Enable and start:

```bash
# Reload systemd
sudo systemctl daemon-reload

# Enable service
sudo systemctl enable asr-backend

# Start service
sudo systemctl start asr-backend

# Check status
sudo systemctl status asr-backend

# View logs
sudo journalctl -u asr-backend -f
```

### Nginx Reverse Proxy

```nginx
upstream asr_backend {
    server 127.0.0.1:8000;
    # Add more servers for load balancing
    # server 127.0.0.1:8001;
    # server 127.0.0.1:8002;
}

server {
    listen 80;
    server_name your-domain.com;

    # Redirect HTTP to HTTPS
    return 301 https://$server_name$request_uri;
}

server {
    listen 443 ssl http2;
    server_name your-domain.com;

    # SSL Configuration
    ssl_certificate /path/to/your/certificate.crt;
    ssl_certificate_key /path/to/your/private.key;
    ssl_protocols TLSv1.2 TLSv1.3;
    ssl_ciphers ECDHE-RSA-AES256-GCM-SHA512:DHE-RSA-AES256-GCM-SHA512:ECDHE-RSA-AES256-GCM-SHA384:DHE-RSA-AES256-GCM-SHA384;
    ssl_prefer_server_ciphers off;

    # Security Headers
    add_header X-Frame-Options DENY;
    add_header X-Content-Type-Options nosniff;
    add_header X-XSS-Protection "1; mode=block";

    # Upload limits for audio files
    client_max_body_size 100M;

    # API endpoints
    location /api/ {
        proxy_pass http://asr_backend;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        
        # Timeout settings for file uploads
        proxy_connect_timeout 60s;
        proxy_send_timeout 60s;
        proxy_read_timeout 60s;
    }

    # Health checks
    location /health/ {
        proxy_pass http://asr_backend;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }

    # WebSocket endpoints
    location /ws/ {
        proxy_pass http://asr_backend;
        proxy_http_version 1.1;
        proxy_set_header Upgrade $http_upgrade;
        proxy_set_header Connection "upgrade";
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
        
        # WebSocket timeout settings
        proxy_connect_timeout 7d;
        proxy_send_timeout 7d;
        proxy_read_timeout 7d;
    }

    # API documentation (optional in production)
    location /docs {
        proxy_pass http://asr_backend;
        proxy_set_header Host $host;
        proxy_set_header X-Real-IP $remote_addr;
        proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
        proxy_set_header X-Forwarded-Proto $scheme;
    }
}
```

## Cloud Deployments

### AWS Deployment

#### Using EC2

1. **Launch EC2 Instance**
   ```bash
   # Choose Amazon Linux 2 or Ubuntu 20.04 LTS
   # Instance type: t3.medium or larger
   # Security group: Allow ports 22, 80, 443
   ```

2. **Setup Instance**
   ```bash
   # Connect to instance
   ssh -i your-key.pem ec2-user@your-instance-ip

   # Install dependencies
   sudo yum update -y
   sudo yum install -y python3 python3-pip git redis
   
   # Start Redis
   sudo systemctl start redis
   sudo systemctl enable redis

   # Deploy application
   git clone <repository-url>
   cd readable-english-asr-backend
   ./setup.sh
   ```

3. **Configure Load Balancer**
   - Create Application Load Balancer
   - Configure target groups for port 8000
   - Set health check to `/health/`
   - Configure SSL certificate

#### Using ECS with Fargate

```yaml
# docker-compose.yml for ECS
version: '3.8'

services:
  asr-backend:
    image: your-account.dkr.ecr.region.amazonaws.com/asr-backend:latest
    ports:
      - "8000:8000"
    environment:
      - REDIS__HOST=your-elasticache-endpoint
      - ENVIRONMENT=production
      - LOG_LEVEL=INFO
    logging:
      driver: awslogs
      options:
        awslogs-group: /ecs/asr-backend
        awslogs-region: us-east-1
        awslogs-stream-prefix: ecs
```

### Google Cloud Platform

#### Using Cloud Run

```yaml
# cloudbuild.yaml
steps:
  - name: 'gcr.io/cloud-builders/docker'
    args: ['build', '-t', 'gcr.io/$PROJECT_ID/asr-backend', '.']
  - name: 'gcr.io/cloud-builders/docker'
    args: ['push', 'gcr.io/$PROJECT_ID/asr-backend']
  - name: 'gcr.io/cloud-builders/gcloud'
    args:
      - 'run'
      - 'deploy'
      - 'asr-backend'
      - '--image'
      - 'gcr.io/$PROJECT_ID/asr-backend'
      - '--region'
      - 'us-central1'
      - '--platform'
      - 'managed'
      - '--allow-unauthenticated'
```

Deploy:
```bash
# Build and deploy
gcloud builds submit --config cloudbuild.yaml

# Set environment variables
gcloud run services update asr-backend \
  --set-env-vars REDIS__HOST=your-memorystore-ip \
  --set-env-vars ENVIRONMENT=production
```

### Kubernetes Deployment

#### Kubernetes Manifests

```yaml
# deployment.yaml
apiVersion: apps/v1
kind: Deployment
metadata:
  name: asr-backend
  labels:
    app: asr-backend
spec:
  replicas: 3
  selector:
    matchLabels:
      app: asr-backend
  template:
    metadata:
      labels:
        app: asr-backend
    spec:
      containers:
      - name: asr-backend
        image: your-registry/asr-backend:latest
        ports:
        - containerPort: 8000
        env:
        - name: REDIS__HOST
          value: "redis-service"
        - name: ENVIRONMENT
          value: "production"
        livenessProbe:
          httpGet:
            path: /health/liveness
            port: 8000
          initialDelaySeconds: 30
          periodSeconds: 10
        readinessProbe:
          httpGet:
            path: /health/readiness
            port: 8000
          initialDelaySeconds: 5
          periodSeconds: 5
        resources:
          requests:
            memory: "512Mi"
            cpu: "250m"
          limits:
            memory: "1Gi"
            cpu: "500m"

---
apiVersion: v1
kind: Service
metadata:
  name: asr-backend-service
spec:
  selector:
    app: asr-backend
  ports:
  - protocol: TCP
    port: 80
    targetPort: 8000
  type: ClusterIP

---
apiVersion: networking.k8s.io/v1
kind: Ingress
metadata:
  name: asr-backend-ingress
  annotations:
    kubernetes.io/ingress.class: nginx
    cert-manager.io/cluster-issuer: letsencrypt-prod
spec:
  tls:
  - hosts:
    - your-domain.com
    secretName: asr-backend-tls
  rules:
  - host: your-domain.com
    http:
      paths:
      - path: /
        pathType: Prefix
        backend:
          service:
            name: asr-backend-service
            port:
              number: 80
```

Deploy:
```bash
# Apply manifests
kubectl apply -f deployment.yaml

# Check deployment
kubectl get pods -l app=asr-backend
kubectl get services
kubectl get ingress
```

## Monitoring and Logging

### Prometheus Metrics

Add to your deployment:

```yaml
# prometheus-config.yaml
global:
  scrape_interval: 15s

scrape_configs:
  - job_name: 'asr-backend'
    static_configs:
      - targets: ['asr-backend-service:80']
    metrics_path: '/health/metrics'
    scrape_interval: 30s
```

### Logging Setup

#### Centralized Logging with ELK Stack

```yaml
# filebeat.yml
filebeat.inputs:
- type: log
  enabled: true
  paths:
    - /var/log/asr/*.log
  fields:
    service: asr-backend
  fields_under_root: true

output.elasticsearch:
  hosts: ["elasticsearch:9200"]

setup.kibana:
  host: "kibana:5601"
```

#### Application Logging Configuration

```python
# logging.json
{
  "version": 1,
  "disable_existing_loggers": false,
  "formatters": {
    "json": {
      "format": "%(asctime)s %(name)s %(levelname)s %(message)s",
      "class": "pythonjsonlogger.jsonlogger.JsonFormatter"
    }
  },
  "handlers": {
    "console": {
      "class": "logging.StreamHandler",
      "formatter": "json"
    },
    "file": {
      "class": "logging.handlers.RotatingFileHandler",
      "filename": "/var/log/asr/app.log",
      "maxBytes": 104857600,
      "backupCount": 5,
      "formatter": "json"
    }
  },
  "root": {
    "level": "INFO",
    "handlers": ["console", "file"]
  }
}
```

## Security Considerations

### Production Security Checklist

- [ ] Enable HTTPS with valid SSL certificates
- [ ] Configure proper CORS origins (no wildcards)
- [ ] Set up authentication/authorization if required
- [ ] Use environment variables for sensitive configuration
- [ ] Enable security headers in reverse proxy
- [ ] Set up rate limiting
- [ ] Configure firewall rules
- [ ] Enable audit logging
- [ ] Use secrets management for credentials
- [ ] Regular security updates

### Environment Variables Security

```bash
# Use a secrets manager in production
export REDIS_PASSWORD=$(aws secretsmanager get-secret-value --secret-id redis-password --query SecretString --output text)
```

### Network Security

```bash
# Firewall rules example (iptables)
sudo iptables -A INPUT -p tcp --dport 22 -s your-admin-ip -j ACCEPT
sudo iptables -A INPUT -p tcp --dport 80 -j ACCEPT
sudo iptables -A INPUT -p tcp --dport 443 -j ACCEPT
sudo iptables -A INPUT -p tcp --dport 8000 -s localhost -j ACCEPT
sudo iptables -A INPUT -j DROP
```

## Performance Tuning

### Application Performance

```bash
# .env.production
WORKERS=4                                    # Number of worker processes
PROCESSING__MAX_CONCURRENT_SESSIONS=200     # Max concurrent sessions
MODELS__BATCH_SIZE=16                       # Processing batch size
REDIS__CONNECTION_POOL_MAX_CONNECTIONS=100  # Redis connection pool
```

### System Performance

```bash
# Increase file descriptor limits
echo "* soft nofile 65536" >> /etc/security/limits.conf
echo "* hard nofile 65536" >> /etc/security/limits.conf

# Optimize kernel parameters
echo "net.core.somaxconn = 1024" >> /etc/sysctl.conf
echo "net.ipv4.tcp_max_syn_backlog = 1024" >> /etc/sysctl.conf
sysctl -p
```

## Troubleshooting

### Common Deployment Issues

1. **Redis Connection Failed**
   ```bash
   # Check Redis status
   redis-cli ping
   
   # Check network connectivity
   telnet redis-host 6379
   ```

2. **High Memory Usage**
   ```bash
   # Monitor memory usage
   docker stats asr-backend
   
   # Adjust model settings
   MODELS__BATCH_SIZE=8
   PROCESSING__MAX_CONCURRENT_SESSIONS=100
   ```

3. **SSL Certificate Issues**
   ```bash
   # Check certificate validity
   openssl x509 -in certificate.crt -text -noout
   
   # Test SSL connection
   openssl s_client -connect your-domain.com:443
   ```

### Health Check Debugging

```bash
# Check application health
curl -f http://localhost:8000/health/

# Check detailed health
curl http://localhost:8000/health/detailed

# Check readiness
curl http://localhost:8000/health/readiness
```

This deployment guide provides comprehensive coverage for various deployment scenarios from development to production cloud deployments.