import os
from dotenv import load_dotenv

load_dotenv()

class Config:
    SECRET_KEY = os.getenv('SECRET_KEY', 'dev-secret-key-change-in-production')
    SESSION_TYPE = 'filesystem'
    SESSION_PERMANENT = False
    SESSION_USE_SIGNER = True
    WTF_CSRF_ENABLED = True
    WTF_CSRF_TIME_LIMIT = 3600  # 1 hour

    # Database
    DATABASE_URI = os.path.join(os.getcwd(), 'millionaire.db')

    # Security
    PERMANENT_SESSION_LIFETIME = 1800  # 30 minutes

    # Debug
    DEBUG = os.getenv('FLASK_DEBUG', 'False').lower() == 'true'

class ProductionConfig(Config):
    DEBUG = False
    SECRET_KEY = os.environ.get('SECRET_KEY') or 'fallback-key-change-this'

class DevelopmentConfig(Config):
    DEBUG = True
