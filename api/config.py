"""Application configuration, read from environment variables."""
import os
import secrets
import warnings
from datetime import timedelta

BASE_DIR = os.path.abspath(os.path.dirname(os.path.dirname(__file__)))


def _database_url():
    url = os.environ.get("DATABASE_URL", f"sqlite:///{os.path.join(BASE_DIR, 'bookameal.db')}")
    # Heroku-style URLs use the deprecated "postgres://" scheme.
    if url.startswith("postgres://"):
        url = url.replace("postgres://", "postgresql://", 1)
    return url


def _secret_key():
    key = os.environ.get("SECRET_KEY")
    if key:
        return key
    warnings.warn(
        "SECRET_KEY is not set; using a random key. Tokens will not survive a restart.",
        stacklevel=2,
    )
    return secrets.token_hex(32)


class Config:
    SECRET_KEY = None  # resolved lazily in create_app so tests don't warn
    SQLALCHEMY_DATABASE_URI = None
    SQLALCHEMY_TRACK_MODIFICATIONS = False
    JWT_EXPIRES = timedelta(hours=int(os.environ.get("JWT_EXPIRES_HOURS", "12")))
    # Comma-separated list of origins allowed to call the API from a browser.
    CORS_ORIGINS = [o.strip() for o in os.environ.get(
        "CORS_ORIGINS", "http://localhost:5173,http://localhost:3000").split(",") if o.strip()]
    # Menus are per weekday; "today" is computed in the caterers' timezone.
    TIMEZONE = os.environ.get("APP_TIMEZONE", "Africa/Kampala")
    # Customers may cancel a pending order for this many minutes after placing it.
    CANCEL_WINDOW_MINUTES = int(os.environ.get("CANCEL_WINDOW_MINUTES", "15"))


class DevelopmentConfig(Config):
    DEBUG = True


class TestingConfig(Config):
    TESTING = True
    SECRET_KEY = "test-secret-key-that-is-long-enough-for-hs256"
    SQLALCHEMY_DATABASE_URI = "sqlite://"


class ProductionConfig(Config):
    DEBUG = False


CONFIGS = {
    "development": DevelopmentConfig,
    "testing": TestingConfig,
    "production": ProductionConfig,
}


def load_config(app, name):
    app.config.from_object(CONFIGS[name])
    if not app.config.get("SECRET_KEY"):
        app.config["SECRET_KEY"] = _secret_key()
    if not app.config.get("SQLALCHEMY_DATABASE_URI"):
        app.config["SQLALCHEMY_DATABASE_URI"] = _database_url()
