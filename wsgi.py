#!/usr/bin/env python3
import sys
import os

# Add the current directory to the Python path
sys.path.insert(0, os.path.dirname(__file__))

# Set environment variable for production
os.environ.setdefault('FLASK_ENV', 'production')

# Import the Flask app
from app import app as application

if __name__ == "__main__":
    application.run()
