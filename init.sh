#!/bin/bash

# Simple setup script for Speech-to-Text Application

echo "🚀 Setting up Speech-to-Text Application..."

# Create virtual environment
echo "🏗️  Creating virtual environment..."
python3 -m venv venv

# Activate virtual environment
echo "🔌 Activating virtual environment..."
source venv/bin/activate

# Upgrade pip
echo "⬆️  Upgrading pip..."
pip3 install --upgrade pip

# Install dependencies
echo "📥 Installing dependencies..."
pip3 install -r requirements.txt

# Create directories
echo "📁 Creating directories..."
mkdir -p models
mkdir -p resources/models
mkdir -p resources/lexicon
mkdir -p logs

# Download Vosk model
#echo "🎤 Downloading Vosk model..."
#cd models
#if command -v wget >/dev/null 2>&1; then
#    wget https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip
#    unzip vosk-model-small-en-us-0.15.zip
#elif command -v curl >/dev/null 2>&1; then
#    curl -L -O https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip
#    unzip vosk-model-small-en-us-0.15.zip
#else
#    echo "⚠️  wget/curl not found. Download manually:"
#    echo "   https://alphacephei.com/vosk/models/vosk-model-small-en-us-0.15.zip"
#    echo "   Extract to: models/"
#fi
#cd ..

# Create environment file
echo "⚙️  Setting up environment..."
if [ ! -f ".env" ]; then
    cp .env.example .env
    echo "📝 Created .env file from template"
fi

echo "✅ Setup complete!"
echo ""
echo "To start the application:"
echo "1. Activate virtual environment: source venv/bin/activate"
echo "2. Run the app: python3 -m app.main"