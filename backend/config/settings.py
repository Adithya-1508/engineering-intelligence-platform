import os
from pathlib import Path
from typing import Optional
from pydantic import Field, SecretStr

# Resolve the project base directory
# Structure: project_root/backend/config/settings.py -> project_root
BASE_DIR = Path(__file__).resolve().parent.parent.parent

try:
    from pydantic_settings import BaseSettings, SettingsConfigDict
    class Settings(BaseSettings):
        """Application Settings using Pydantic v2 Settings Management."""
        
        ENVIRONMENT: str = Field("development", description="Current environment (development, production, testing)")
        DEBUG: bool = Field(True, description="Enable debug mode")
        APP_NAME: str = Field("Engineering Intelligence Platform", description="Application Name")
        HOST: str = Field("0.0.0.0", description="Application host bind address")
        PORT: int = Field(8000, description="Application port")
        
        # API Keys & Third-party Integrations
        NVIDIA_API_KEY: Optional[SecretStr] = Field(None, description="NVIDIA NIM API Key")
        NVIDIA_BASE_URL: str = Field("https://integrate.api.nvidia.com/v1", description="NVIDIA NIM base URL")
        
        # Capability Models
        PLANNING_MODEL: str = Field("z-ai/glm-5.1", description="Planning model identifier")
        REASONING_MODEL: str = Field("z-ai/glm-5.1", description="Reasoning model identifier")
        EXTRACTION_MODEL: str = Field("z-ai/glm-5.1", description="Extraction model identifier")
        CODING_MODEL: str = Field("deepseek-ai/deepseek-v4-pro", description="Coding model identifier")
        EMBEDDING_MODEL: str = Field("baai/bge-m3", description="Embedding model identifier")
        RERANKING_MODEL: str = Field("nv-rerank-qa-mistral-4b:1", description="Reranking model identifier")
        EMBEDDING_VERSION: str = Field("1", description="Embedding version parameter")
        LLM_CACHE_ENABLED: bool = Field(True, description="Enable LLM sqlite cache")
        
        # Git config
        GIT_COMMITTER_NAME: str = Field("Engineering Intelligence Bot", description="Git Committer Name")
        GIT_COMMITTER_EMAIL: str = Field("bot@engineering-intelligence.local", description="Git Committer Email")
        
        # Database
        DATABASE_URL: str = Field("sqlite:///./engineering_intelligence.db", description="Database connection URL")
        
        # Workspace Root
        WORKSPACE_ROOT: str = Field(default_factory=lambda: os.getenv("PLATFORM_WORKSPACE_ROOT", os.getcwd()), description="Workspace root path")
        
        # Logging config
        LOG_LEVEL: str = Field("INFO", description="Log verbosity level (DEBUG, INFO, WARNING, ERROR, CRITICAL)")
        LOG_FORMAT: str = Field("human", description="Log output format (human, json)")

        # Path helper
        BASE_DIR: Path = BASE_DIR

        model_config = SettingsConfigDict(
            env_file=(str(BASE_DIR / ".env"), str(BASE_DIR / ".env.local")),
            env_file_encoding="utf-8",
            extra="ignore",
            case_sensitive=True
        )

except ImportError:
    from pydantic import BaseSettings  # type: ignore
    class Settings(BaseSettings):  # type: ignore
        """Application Settings using Pydantic v1 Settings Management."""
        
        ENVIRONMENT: str = Field("development", description="Current environment (development, production, testing)")
        DEBUG: bool = Field(True, description="Enable debug mode")
        APP_NAME: str = Field("Engineering Intelligence Platform", description="Application Name")
        HOST: str = Field("0.0.0.0", description="Application host bind address")
        PORT: int = Field(8000, description="Application port")
        
        # API Keys & Third-party Integrations
        NVIDIA_API_KEY: Optional[SecretStr] = Field(None, description="NVIDIA NIM API Key")
        NVIDIA_BASE_URL: str = Field("https://integrate.api.nvidia.com/v1", description="NVIDIA NIM base URL")
        
        # Capability Models
        PLANNING_MODEL: str = Field("z-ai/glm-5.1", description="Planning model identifier")
        REASONING_MODEL: str = Field("z-ai/glm-5.1", description="Reasoning model identifier")
        EXTRACTION_MODEL: str = Field("z-ai/glm-5.1", description="Extraction model identifier")
        CODING_MODEL: str = Field("deepseek-ai/deepseek-v4-pro", description="Coding model identifier")
        EMBEDDING_MODEL: str = Field("baai/bge-m3", description="Embedding model identifier")
        RERANKING_MODEL: str = Field("nv-rerank-qa-mistral-4b:1", description="Reranking model identifier")
        EMBEDDING_VERSION: str = Field("1", description="Embedding version parameter")
        LLM_CACHE_ENABLED: bool = Field(True, description="Enable LLM sqlite cache")
        
        # Git config
        GIT_COMMITTER_NAME: str = Field("Engineering Intelligence Bot", description="Git Committer Name")
        GIT_COMMITTER_EMAIL: str = Field("bot@engineering-intelligence.local", description="Git Committer Email")
        
        # Database
        DATABASE_URL: str = Field("sqlite:///./engineering_intelligence.db", description="Database connection URL")
        
        # Workspace Root
        WORKSPACE_ROOT: str = Field(default_factory=lambda: os.getenv("PLATFORM_WORKSPACE_ROOT", os.getcwd()), description="Workspace root path")
        
        # Logging config
        LOG_LEVEL: str = Field("INFO", description="Log verbosity level (DEBUG, INFO, WARNING, ERROR, CRITICAL)")
        LOG_FORMAT: str = Field("human", description="Log output format (human, json)")

        # Path helper
        BASE_DIR: Path = BASE_DIR

        class Config:
            env_file = str(BASE_DIR / ".env")
            env_file_encoding = "utf-8"
            extra = "ignore"
            case_sensitive = True

    # Patch fields mapping manually for multiple env files if needed in Pydantic v1
    # BaseSettings automatically loads .env, we can override or extend manually if required.


# Add helper property to Settings to fetch Nvidia API Key as clean string
def _get_nvidia_api_key_str(self) -> Optional[str]:
    if self.NVIDIA_API_KEY is None:
        return None
    if isinstance(self.NVIDIA_API_KEY, str):
        return self.NVIDIA_API_KEY
    return self.NVIDIA_API_KEY.get_secret_value()

# Bind helper property
Settings.nvidia_api_key_str = property(_get_nvidia_api_key_str)

# Instantiated settings object
settings = Settings()
