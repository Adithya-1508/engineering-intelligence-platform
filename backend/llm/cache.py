import json
import hashlib
import sqlite3
import logging
from datetime import datetime
from typing import Any, Dict, Optional

from backend.config.settings import settings

logger = logging.getLogger(__name__)

def _get_db_path() -> str:
    db_url = settings.DATABASE_URL
    if db_url.startswith("sqlite:///"):
        return db_url.replace("sqlite:///", "")
    return "engineering_intelligence.db"

def _connect() -> sqlite3.Connection:
    db_path = _get_db_path()
    conn = sqlite3.connect(db_path, timeout=30.0, check_same_thread=False)
    conn.execute("PRAGMA journal_mode = WAL;")
    return conn

def init_cache_db() -> None:
    """Initializes the cache table inside the SQLite database if it does not exist."""
    if not settings.LLM_CACHE_ENABLED:
        return
    try:
        conn = _connect()
        cursor = conn.cursor()
        cursor.execute("""
            CREATE TABLE IF NOT EXISTS llm_cache (
                prompt_hash TEXT PRIMARY KEY,
                capability TEXT NOT NULL,
                model_name TEXT NOT NULL,
                response_text TEXT NOT NULL,
                created_at TEXT NOT NULL
            );
        """)
        conn.commit()
        conn.close()
    except Exception as e:
        logger.warning(f"Failed to initialize SQLite LLM Cache DB: {e}")

class LLMCache:
    """
    Local SQLite Cache for storing LLM completions, embeddings, and reranker outputs.
    Saves API costs and ensures consistent responses for repeating queries.
    """
    
    @staticmethod
    def _compute_hash(capability: str, model_name: str, payload: Any) -> str:
        # Convert payload to a canonical JSON string to ensure stable hashing
        payload_str = json.dumps(payload, sort_keys=True)
        raw_key = f"{capability}:{model_name}:{payload_str}".encode("utf-8")
        return hashlib.sha256(raw_key).hexdigest()

    @classmethod
    def get(cls, capability: str, model_name: str, payload: Any) -> Optional[str]:
        """
        Retrieves cached response from the database.
        Returns response string if found, otherwise None.
        """
        if not settings.LLM_CACHE_ENABLED:
            return None
            
        prompt_hash = cls._compute_hash(capability, model_name, payload)
        try:
            conn = _connect()
            cursor = conn.cursor()
            cursor.execute(
                "SELECT response_text FROM llm_cache WHERE prompt_hash = ?",
                (prompt_hash,)
            )
            row = cursor.fetchone()
            conn.close()
            if row:
                logger.debug(f"[LLM Cache] Hit for capability {capability} with model {model_name}")
                return row[0]
        except Exception as e:
            logger.warning(f"Error querying SQLite LLM Cache: {e}")
            
        return None

    @classmethod
    def set(cls, capability: str, model_name: str, payload: Any, response_text: str) -> None:
        """
        Saves response string to the cache.
        """
        if not settings.LLM_CACHE_ENABLED:
            return
            
        prompt_hash = cls._compute_hash(capability, model_name, payload)
        try:
            conn = _connect()
            cursor = conn.cursor()
            cursor.execute(
                "INSERT OR REPLACE INTO llm_cache (prompt_hash, capability, model_name, response_text, created_at) "
                "VALUES (?, ?, ?, ?, ?)",
                (prompt_hash, capability, model_name, response_text, datetime.utcnow().isoformat())
            )
            conn.commit()
            conn.close()
            logger.debug(f"[LLM Cache] Saved entry for capability {capability} with model {model_name}")
        except Exception as e:
            logger.warning(f"Error writing to SQLite LLM Cache: {e}")

    @staticmethod
    def clear() -> None:
        """Clears all entries from the LLM cache."""
        try:
            conn = _connect()
            cursor = conn.cursor()
            cursor.execute("DELETE FROM llm_cache;")
            conn.commit()
            conn.close()
            logger.info("Cleared SQLite LLM Cache.")
        except Exception as e:
            logger.warning(f"Failed to clear SQLite LLM Cache: {e}")

# Initialize the cache database table immediately on import
init_cache_db()
