#!/bin/bash

# Google Maps Lead Scraper Startup Script

echo "🗺️  Starting Google Maps Lead Scraper..."

# Check if virtual environment exists
if [ ! -d "venv" ]; then
    echo "📦 Creating virtual environment..."
    python3 -m venv venv
fi

# Activate virtual environment
echo "🔧 Activating virtual environment..."
source venv/bin/activate

# Install dependencies if needed
if [ ! -f "venv/pyvenv.cfg" ] || ! pip list | grep -q "fastapi"; then
    echo "📥 Installing dependencies..."
    pip install -e .
    
    echo "🎭 Installing Playwright browsers..."
    playwright install chromium
fi

# Start the application
echo "🚀 Starting server on http://localhost:8000"
echo "📊 Web interface: http://localhost:8000"
echo "📚 API docs: http://localhost:8000/docs"
echo ""
echo "Press Ctrl+C to stop the server"
echo ""

python -m app.main