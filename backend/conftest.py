import os
import sys
from pathlib import Path
import pytest

# Ensure project directories are in sys.path to enable seamless relative imports in tests
backend_dir = Path(__file__).resolve().parent
project_root = backend_dir.parent
sys.path.insert(0, str(project_root))
sys.path.insert(0, str(backend_dir))

# Force testing environment variables BEFORE loading any settings or database configurations
os.environ["ENVIRONMENT"] = "testing"
os.environ["DEBUG"] = "False"
os.environ["DATABASE_URL"] = "sqlite:///:memory:"
os.environ["LOG_LEVEL"] = "WARNING"  # Set warnings only to reduce CLI test clutter
os.environ["LOG_FORMAT"] = "human"

# Prevent third-party AI client initialization failures by supplying a mock key if empty
if not os.environ.get("NVIDIA_API_KEY"):
    os.environ["NVIDIA_API_KEY"] = "test_nvidia_api_key_placeholder"

# Import settings after environment variables have been forced
from backend.config import settings


@pytest.fixture(scope="session", autouse=True)
def initialize_test_logging():
    """
    Autouse fixture to configure the logging formatter specifically for test output capture.
    """
    from backend.utils.logging import setup_logging
    setup_logging(log_level="WARNING", log_format="human")


@pytest.fixture(scope="session")
def app_settings():
    """
    Returns the global application settings instance modified for testing.
    """
    return settings


@pytest.fixture
def mock_env(monkeypatch):
    """
    Fixture to easily modify environment variables in individual test isolation.
    """
    class EnvManager:
        def set(self, key: str, value: str):
            monkeypatch.setenv(key, value)
        def delete(self, key: str):
            monkeypatch.delenv(key, raising=False)
            
    return EnvManager()
