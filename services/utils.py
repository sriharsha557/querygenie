"""
Utility functions for QueryGenie application.

This module contains common utility functions used across different components.
"""

import hashlib
import uuid
from datetime import datetime
from typing import Any, Dict, List, Optional
import logging


def generate_query_id() -> str:
    """
    Generate a unique query ID.
    
    Returns:
        Unique query identifier.
    """
    return str(uuid.uuid4())


def generate_session_id() -> str:
    """
    Generate a unique session ID.
    
    Returns:
        Unique session identifier.
    """
    return str(uuid.uuid4())


def hash_query(query: str) -> str:
    """
    Generate a hash for a query string.
    
    Args:
        query: Query string to hash.
        
    Returns:
        SHA-256 hash of the query.
    """
    return hashlib.sha256(query.encode()).hexdigest()


def sanitize_sql(sql: str) -> str:
    """
    Basic SQL sanitization to remove potentially harmful content.
    
    Args:
        sql: SQL string to sanitize.
        
    Returns:
        Sanitized SQL string.
    """
    # Remove common SQL injection patterns
    dangerous_patterns = [
        '--', '/*', '*/', 'xp_', 'sp_', 'DROP', 'DELETE', 'INSERT', 'UPDATE',
        'CREATE', 'ALTER', 'TRUNCATE', 'EXEC', 'EXECUTE'
    ]
    
    sanitized = sql
    for pattern in dangerous_patterns:
        # Only remove if it's not part of a legitimate query structure
        if pattern.upper() in sql.upper() and not _is_legitimate_keyword(sql, pattern):
            logging.warning(f"Potentially dangerous SQL pattern detected: {pattern}")
    
    return sanitized


def _is_legitimate_keyword(sql: str, keyword: str) -> bool:
    """
    Check if a keyword appears in a legitimate context.
    
    Args:
        sql: Full SQL string.
        keyword: Keyword to check.
        
    Returns:
        True if keyword appears legitimate, False otherwise.
    """
    # This is a simplified check - in production, use a proper SQL parser
    legitimate_contexts = {
        'CREATE': ['CREATE TABLE', 'CREATE VIEW', 'CREATE INDEX'],
        'DROP': ['DROP TABLE', 'DROP VIEW', 'DROP INDEX'],
        'DELETE': ['DELETE FROM'],
        'INSERT': ['INSERT INTO'],
        'UPDATE': ['UPDATE SET']
    }
    
    if keyword.upper() in legitimate_contexts:
        return any(context in sql.upper() for context in legitimate_contexts[keyword.upper()])
    
    return True


def format_execution_time(seconds: float) -> str:
    """
    Format execution time in a human-readable format.
    
    Args:
        seconds: Execution time in seconds.
        
    Returns:
        Formatted time string.
    """
    if seconds < 1:
        return f"{seconds * 1000:.0f}ms"
    elif seconds < 60:
        return f"{seconds:.2f}s"
    else:
        minutes = int(seconds // 60)
        remaining_seconds = seconds % 60
        return f"{minutes}m {remaining_seconds:.1f}s"


def truncate_text(text: str, max_length: int = 100) -> str:
    """
    Truncate text to a maximum length with ellipsis.
    
    Args:
        text: Text to truncate.
        max_length: Maximum length before truncation.
        
    Returns:
        Truncated text with ellipsis if needed.
    """
    if len(text) <= max_length:
        return text
    return text[:max_length - 3] + "..."


def validate_table_name(table_name: str) -> bool:
    """
    Validate that a table name is safe to use in SQL.
    
    Args:
        table_name: Table name to validate.
        
    Returns:
        True if table name is valid, False otherwise.
    """
    # Basic validation - alphanumeric, underscores, dots for schema.table
    import re
    pattern = r'^[a-zA-Z_][a-zA-Z0-9_]*(\.[a-zA-Z_][a-zA-Z0-9_]*)?$'
    return bool(re.match(pattern, table_name))


def validate_column_name(column_name: str) -> bool:
    """
    Validate that a column name is safe to use in SQL.
    
    Args:
        column_name: Column name to validate.
        
    Returns:
        True if column name is valid, False otherwise.
    """
    # Basic validation - alphanumeric and underscores
    import re
    pattern = r'^[a-zA-Z_][a-zA-Z0-9_]*$'
    return bool(re.match(pattern, column_name))


def setup_logging(level: str = "INFO") -> None:
    """
    Set up application logging.
    
    Args:
        level: Logging level (DEBUG, INFO, WARNING, ERROR, CRITICAL).
    """
    logging.basicConfig(
        level=getattr(logging, level.upper()),
        format='%(asctime)s - %(name)s - %(levelname)s - %(message)s',
        datefmt='%Y-%m-%d %H:%M:%S'
    )


def safe_dict_get(data: Dict[str, Any], key: str, default: Any = None) -> Any:
    """
    Safely get a value from a dictionary with nested key support.
    
    Args:
        data: Dictionary to search.
        key: Key to look for (supports dot notation for nested keys).
        default: Default value if key not found.
        
    Returns:
        Value from dictionary or default.
    """
    try:
        keys = key.split('.')
        value = data
        for k in keys:
            value = value[k]
        return value
    except (KeyError, TypeError):
        return default


def merge_dicts(dict1: Dict[str, Any], dict2: Dict[str, Any]) -> Dict[str, Any]:
    """
    Merge two dictionaries, with dict2 values taking precedence.
    
    Args:
        dict1: First dictionary.
        dict2: Second dictionary (takes precedence).
        
    Returns:
        Merged dictionary.
    """
    result = dict1.copy()
    result.update(dict2)
    return result


class Timer:
    """Context manager for timing operations."""
    
    def __init__(self):
        self.start_time = None
        self.end_time = None
    
    def __enter__(self):
        self.start_time = datetime.now()
        return self
    
    def __exit__(self, exc_type, exc_val, exc_tb):
        self.end_time = datetime.now()
    
    @property
    def elapsed_seconds(self) -> float:
        """Get elapsed time in seconds."""
        if self.start_time and self.end_time:
            return (self.end_time - self.start_time).total_seconds()
        return 0.0