from pydantic import SecretStr
from backend.config import settings

def test_settings_load_defaults():
    """
    Verifies that configurations load default parameters correctly.
    """
    assert settings.APP_NAME == "Engineering Intelligence Platform"
    assert settings.ENVIRONMENT == "testing"  # Overridden by conftest.py
    assert settings.DEBUG is False  # Overridden by conftest.py
    assert "sqlite://" in settings.DATABASE_URL  # Memory DB overridden by conftest.py

def test_nvidia_api_key_helper():
    """
    Validates that the nvidia_api_key_str helper cleanly retrieves the secret value.
    """
    # Verify key exists and resolves to string
    api_key_str = settings.nvidia_api_key_str
    assert api_key_str is not None
    assert isinstance(api_key_str, str)
    assert api_key_str == "test_nvidia_api_key_placeholder"
