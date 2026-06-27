import json
import logging
from backend.utils.logging import HumanFormatter, JSONFormatter, setup_logging

def test_setup_logging_runs():
    """
    Ensures that logging setup runs successfully without throwing configuration errors.
    """
    setup_logging(log_level="WARNING", log_format="human")
    logger = logging.getLogger("test_logger")
    assert logger.getEffectiveLevel() == logging.WARNING

def test_json_formatter_structure():
    """
    Validates that JSONFormatter outputs standard log details in valid JSON format.
    """
    formatter = JSONFormatter()
    record = logging.LogRecord(
        name="test_json",
        level=logging.INFO,
        pathname="test_file.py",
        lineno=10,
        msg="Sample log message for testing",
        args=None,
        exc_info=None
    )
    
    formatted_str = formatter.format(record)
    parsed_json = json.loads(formatted_str)
    
    assert parsed_json["level"] == "INFO"
    assert parsed_json["logger"] == "test_json"
    assert parsed_json["message"] == "Sample log message for testing"
    assert "timestamp" in parsed_json
    assert "path" in parsed_json

def test_human_formatter_color():
    """
    Validates that HumanFormatter compiles output strings properly.
    """
    formatter = HumanFormatter(use_color=False)
    record = logging.LogRecord(
        name="test_human",
        level=logging.WARNING,
        pathname="test_file.py",
        lineno=25,
        msg="Sample warning message",
        args=None,
        exc_info=None
    )
    
    formatted_str = formatter.format(record)
    assert "WARNING" in formatted_str
    assert "test_human" in formatted_str
    assert "Sample warning message" in formatted_str
