import os
from datetime import timedelta
from dotenv import load_dotenv

load_dotenv()

BASE_DIR = os.path.abspath(os.path.dirname(__file__))

class Config:
    SECRET_KEY = os.environ.get('SECRET_KEY', 'coldguard-industrial-iot-super-secret-key-2026')
    JWT_SECRET_KEY = os.environ.get('JWT_SECRET_KEY', 'coldguard-jwt-auth-token-secret-key-2026')
    JWT_ACCESS_TOKEN_EXPIRES = timedelta(hours=12)

    # Database: Supports SQLite out-of-the-box and MySQL via environment variable
    # Example for MySQL: mysql+pymysql://root:password@localhost:3306/coldguard_db
    DATABASE_URL = os.environ.get('DATABASE_URL')
    if DATABASE_URL:
        SQLALCHEMY_DATABASE_URI = DATABASE_URL
    else:
        # Default fallback to high-performance local SQLite database
        db_path = os.path.join(BASE_DIR, 'coldguard.db')
        SQLALCHEMY_DATABASE_URI = f"sqlite:///{db_path}"

    SQLALCHEMY_TRACK_MODIFICATIONS = False
    SQLALCHEMY_ENGINE_OPTIONS = {
        'pool_recycle': 280,
        'pool_pre_ping': True,
    } if 'mysql' in (DATABASE_URL or '') else {}

    # Simulation engine parameters
    SIMULATION_ENABLED = os.environ.get('SIMULATION_ENABLED', 'true').lower() == 'true'
    SIMULATION_INTERVAL_SECONDS = float(os.environ.get('SIMULATION_INTERVAL_SECONDS', 3.5))

    # Hardware Ingestion API Key master default for rapid testing
    MASTER_INGESTION_API_KEY = os.environ.get('MASTER_INGESTION_API_KEY', 'CG-HW-MASTER-99218')

    CORS_HEADERS = 'Content-Type'
