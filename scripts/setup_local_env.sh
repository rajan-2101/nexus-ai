#!/bin/bash
# scripts/setup_local_env.sh
# Resolve script directory to make execution working-directory independent
SCRIPT_DIR="$( cd "$( dirname "${BASH_SOURCE[0]}" )" &> /dev/null && pwd )"
cd "$SCRIPT_DIR/.."

# Sets up local python virtual environment and downloads required libraries.
# Run: chmod +x scripts/setup_local_env.sh && ./scripts/setup_local_env.sh

set -e

echo "=== Setting up nexus-ai developer environment ==="

# Check Python version
python3 --version || { echo "Python 3 is required but not installed. Exiting."; exit 1; }

# Create virtualenv
if [ ! -d "venv" ]; then
    echo "Creating virtual environment in venv/..."
    python3 -m venv venv
else
    echo "Virtual environment already exists."
fi

# Activate virtualenv
echo "Activating virtual environment..."
source venv/bin/activate

# Upgrade pip
pip install --upgrade pip

# Install requirements
if [ -f "requirements-dev.txt" ]; then
    echo "Installing dev requirements..."
    pip install -r requirements-dev.txt
else
    echo "Warning: requirements-dev.txt not found!"
fi

# Copy environment variables template if it doesn't exist
if [ ! -f ".env" ]; then
    echo "Creating .env from template..."
    cp .env.example .env
    echo ".env created. Please configure your AWS region and secrets."
else
    echo ".env already exists, skipping copy."
fi

echo "=== Local environment setup completed successfully! ==="
echo "To activate: source venv/bin/activate"
