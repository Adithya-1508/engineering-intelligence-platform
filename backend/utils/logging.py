import json
import logging
import sys
from datetime import datetime, timezone
from typing import Any, Dict, Optional

class JSONFormatter(logging.Formatter):
    """
    Structured JSON formatter for production, containers, and centralized logging systems.
    """
    def format(self, record: logging.LogRecord) -> str:
        log_data: Dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=timezone.utc).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "path": f"{record.pathname}:{record.lineno}",
            "function": record.funcName,
        }
        
        # Include exception traceback if present
        if record.exc_info:
            log_data["exception"] = self.formatException(record.exc_info)
            
        # Extract custom extra keys passed with the log
        extra_keys = {
            key: val
            for key, val in record.__dict__.items()
            if key not in {
                "args", "asctime", "created", "exc_info", "exc_text", "filename",
                "funcName", "levelname", "levelno", "lineno", "module", "msecs",
                "msg", "name", "pathname", "process", "processName", "relativeCreated",
                "stack_info", "thread", "threadName"
            }
        }
        if extra_keys:
            log_data["extra"] = extra_keys
            
        return json.dumps(log_data)


class HumanFormatter(logging.Formatter):
    """
    Visually clean, color-supported formatter for local developer terminal output.
    """
    # ANSI escape codes for local console styling
    COLORS = {
        logging.DEBUG: "\033[36m",     # Cyan
        logging.INFO: "\033[32m",      # Green
        logging.WARNING: "\033[33m",   # Yellow
        logging.ERROR: "\033[31m",     # Red
        logging.CRITICAL: "\033[41m\033[37m",  # Red background, White text
    }
    RESET = "\033[0m"

    def __init__(self, use_color: bool = True):
        super().__init__()
        # Enable colors only if running on a real terminal
        self.use_color = use_color and sys.stdout.isatty()

    def format(self, record: logging.LogRecord) -> str:
        timestamp = datetime.fromtimestamp(record.created).strftime("%Y-%m-%d %H:%M:%S")
        level_name = record.levelname
        
        if self.use_color and record.levelno in self.COLORS:
            level_name = f"{self.COLORS[record.levelno]}{level_name:<8}{self.RESET}"
        else:
            level_name = f"{level_name:<8}"
            
        log_message = f"[{timestamp}] {level_name} [{record.name}] {record.getMessage()}"
        
        # Append traceback if an exception occurred
        if record.exc_info:
            log_message += "\n" + self.formatException(record.exc_info)
            
        return log_message


def setup_logging(
    log_level: Optional[str] = None,
    log_format: Optional[str] = None
) -> None:
    """
    Initializes root logger and configures unified formatting across the application.
    Automatically redirects standard logging from uvicorn, sqlalchemy, etc.
    """
    from backend.config import settings

    level = (log_level or settings.LOG_LEVEL).upper()
    fmt = log_format or settings.LOG_FORMAT

    # Retrieve valid level constant
    numeric_level = getattr(logging, level, logging.INFO)

    root_logger = logging.getLogger()
    root_logger.setLevel(numeric_level)

    # Clean existing handlers to avoid duplication in container output
    if root_logger.handlers:
        for handler in root_logger.handlers[:]:
            root_logger.removeHandler(handler)

    # Use standard error as the main destination for structured log routing
    stream_handler = logging.StreamHandler(sys.stderr)
    
    if fmt.lower() == "json":
        stream_handler.setFormatter(JSONFormatter())
    else:
        stream_handler.setFormatter(HumanFormatter())

    root_logger.addHandler(stream_handler)

    # Redirect logging from popular third-party tools to the root logger configuration
    intercepted_loggers = [
        "uvicorn",
        "uvicorn.error",
        "uvicorn.access",
        "sqlalchemy.engine",
        "gunicorn.error",
        "gunicorn.access",
        "alembic",
    ]
    for logger_name in intercepted_loggers:
        third_party_logger = logging.getLogger(logger_name)
        third_party_logger.handlers = []
        third_party_logger.propagate = True

    logging.getLogger(__name__).info(
        f"Logging system initialized. level={level}, format={fmt}"
    )


def get_logger(name: str) -> logging.Logger:
    """
    Helper function to get a named logger instance.
    """
    return logging.getLogger(name)
