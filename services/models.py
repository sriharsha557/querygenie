"""
Core data models for QueryGenie NL2SQL application.

This module defines the fundamental data structures used throughout the application
for schema metadata, query results, feedback, and other core entities.
"""

from dataclasses import dataclass, field
from datetime import datetime
from typing import List, Optional, Dict, Any
import pandas as pd


@dataclass
class Column:
    """Represents a database column with metadata."""
    name: str
    data_type: str
    nullable: bool
    description: Optional[str] = None


@dataclass
class ForeignKey:
    """Represents a foreign key relationship."""
    column: str
    referenced_table: str
    referenced_column: str


@dataclass
class Table:
    """Represents a database table with its columns and relationships."""
    name: str
    columns: List[Column]
    description: Optional[str] = None
    primary_keys: List[str] = field(default_factory=list)
    foreign_keys: List[ForeignKey] = field(default_factory=list)


@dataclass
class Relationship:
    """Represents a relationship between tables."""
    from_table: str
    from_column: str
    to_table: str
    to_column: str
    relationship_type: str  # 'one_to_many', 'many_to_one', 'many_to_many'


@dataclass
class SchemaMetadata:
    """Complete schema metadata for a database."""
    database: str
    schema: str
    tables: List[Table]
    relationships: List[Relationship]
    last_updated: datetime


@dataclass
class SchemaContext:
    """Schema context used for query generation."""
    relevant_tables: List[Table]
    relationships: List[Relationship]
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class ValidationResult:
    """Result of SQL validation."""
    is_valid: bool
    errors: List[str] = field(default_factory=list)
    warnings: List[str] = field(default_factory=list)


@dataclass
class SQLResult:
    """Result of SQL generation and validation."""
    sql: str
    validation: ValidationResult
    explanation: Optional[str] = None
    confidence_score: Optional[float] = None


@dataclass
class QueryResult:
    """Result of query execution."""
    sql: str
    data: Optional[pd.DataFrame] = None
    execution_time: float = 0.0
    row_count: int = 0
    error: Optional[str] = None
    success: bool = True


@dataclass
class FeedbackData:
    """User feedback for a query."""
    query_id: str
    nl_query: str
    generated_sql: str
    rating: int  # 1 for thumbs up, -1 for thumbs down, 0 for neutral
    comment: Optional[str] = None
    timestamp: datetime = field(default_factory=datetime.now)
    user_id: Optional[str] = None
    session_id: Optional[str] = None
    execution_success: bool = True


@dataclass
class FeedbackRecord:
    """Feedback record for export and analysis."""
    id: str
    feedback_data: FeedbackData
    created_at: datetime


@dataclass
class FeedbackAnalytics:
    """Analytics summary of feedback data."""
    total_feedback: int
    positive_feedback: int
    negative_feedback: int
    average_rating: float
    common_issues: List[str]
    improvement_suggestions: List[str]


@dataclass
class SimilarQuery:
    """Similar query result from vector search."""
    query: str
    sql: str
    similarity_score: float
    metadata: Dict[str, Any] = field(default_factory=dict)


@dataclass
class DateRange:
    """Date range for filtering operations."""
    start_date: datetime
    end_date: datetime


@dataclass
class ConnectionConfig:
    """Configuration for database connections."""
    account: str
    user: str
    password: str
    warehouse: str
    database: str
    schema: str
    role: Optional[str] = None
    
    def to_dict(self) -> Dict[str, str]:
        """Convert to dictionary for connection parameters."""
        config = {
            'account': self.account,
            'user': self.user,
            'password': self.password,
            'warehouse': self.warehouse,
            'database': self.database,
            'schema': self.schema
        }
        if self.role:
            config['role'] = self.role
        return config


@dataclass
class AppConfig:
    """Application configuration settings."""
    openai_api_key: str
    openai_api_base: Optional[str] = None
    openai_api_version: Optional[str] = None
    model_name: str = "gpt-4"
    embedding_model: str = "text-embedding-ada-002"
    max_tokens: int = 2000
    temperature: float = 0.1
    enable_vector_db: bool = False
    cache_ttl_seconds: int = 3600
    max_query_time_seconds: int = 30
    enable_developer_mode: bool = False