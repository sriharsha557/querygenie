"""
Interface definitions for QueryGenie components.

This module defines abstract base classes and protocols that establish
contracts for different components of the system.
"""

from abc import ABC, abstractmethod
from typing import List, Optional, Dict, Any
from services.models import (
    SchemaMetadata, SchemaContext, QueryResult, SQLResult, 
    FeedbackData, FeedbackRecord, FeedbackAnalytics, SimilarQuery,
    ValidationResult, DateRange, ConnectionConfig
)


class SchemaManagerInterface(ABC):
    """Interface for schema management operations."""
    
    @abstractmethod
    def ingest_schema(self, connection_config: ConnectionConfig) -> SchemaMetadata:
        """
        Ingest schema metadata from database.
        
        Args:
            connection_config: Database connection configuration.
            
        Returns:
            Complete schema metadata.
        """
        pass
    
    @abstractmethod
    def generate_descriptions(self, schema: SchemaMetadata) -> SchemaMetadata:
        """
        Generate descriptions for tables and columns using LLM.
        
        Args:
            schema: Schema metadata to enhance with descriptions.
            
        Returns:
            Schema metadata with generated descriptions.
        """
        pass
    
    @abstractmethod
    def update_schema_cache(self, metadata: SchemaMetadata) -> None:
        """
        Update cached schema metadata.
        
        Args:
            metadata: Schema metadata to cache.
        """
        pass
    
    @abstractmethod
    def get_schema_context(self, query: str, schema: SchemaMetadata) -> SchemaContext:
        """
        Get relevant schema context for a query.
        
        Args:
            query: Natural language query.
            schema: Complete schema metadata.
            
        Returns:
            Relevant schema context for query generation.
        """
        pass


class NL2SQLEngineInterface(ABC):
    """Interface for natural language to SQL translation."""
    
    @abstractmethod
    def translate_query(self, nl_query: str, schema_context: SchemaContext) -> SQLResult:
        """
        Translate natural language query to SQL.
        
        Args:
            nl_query: Natural language query.
            schema_context: Relevant schema context.
            
        Returns:
            Generated SQL with validation results.
        """
        pass
    
    @abstractmethod
    def validate_sql(self, sql: str) -> ValidationResult:
        """
        Validate generated SQL syntax and structure.
        
        Args:
            sql: SQL query to validate.
            
        Returns:
            Validation results with errors and warnings.
        """
        pass
    
    @abstractmethod
    def optimize_query(self, sql: str) -> str:
        """
        Optimize SQL query for performance.
        
        Args:
            sql: Original SQL query.
            
        Returns:
            Optimized SQL query.
        """
        pass
    
    @abstractmethod
    def explain_translation(self, nl_query: str, sql: str) -> str:
        """
        Explain how natural language was translated to SQL.
        
        Args:
            nl_query: Original natural language query.
            sql: Generated SQL query.
            
        Returns:
            Human-readable explanation of the translation.
        """
        pass


class QueryExecutorInterface(ABC):
    """Interface for query execution operations."""
    
    @abstractmethod
    def execute_query(self, sql: str, connection_config: ConnectionConfig) -> QueryResult:
        """
        Execute SQL query against database.
        
        Args:
            sql: SQL query to execute.
            connection_config: Database connection configuration.
            
        Returns:
            Query execution results.
        """
        pass
    
    @abstractmethod
    def test_connection(self, connection_config: ConnectionConfig) -> bool:
        """
        Test database connection.
        
        Args:
            connection_config: Database connection configuration.
            
        Returns:
            True if connection successful, False otherwise.
        """
        pass


class FeedbackManagerInterface(ABC):
    """Interface for feedback collection and management."""
    
    @abstractmethod
    def store_feedback(self, feedback: FeedbackData) -> bool:
        """
        Store user feedback.
        
        Args:
            feedback: Feedback data to store.
            
        Returns:
            True if storage successful, False otherwise.
        """
        pass
    
    @abstractmethod
    def export_feedback_data(self, date_range: DateRange) -> List[FeedbackRecord]:
        """
        Export feedback data for analysis.
        
        Args:
            date_range: Date range for feedback export.
            
        Returns:
            List of feedback records.
        """
        pass
    
    @abstractmethod
    def analyze_feedback_trends(self) -> FeedbackAnalytics:
        """
        Analyze feedback trends and patterns.
        
        Returns:
            Feedback analytics summary.
        """
        pass


class VectorDatabaseInterface(ABC):
    """Interface for vector database operations."""
    
    @abstractmethod
    def create_embeddings(self, text: str) -> List[float]:
        """
        Create embeddings for text.
        
        Args:
            text: Text to create embeddings for.
            
        Returns:
            Vector embeddings.
        """
        pass
    
    @abstractmethod
    def store_schema_embeddings(self, schema: SchemaMetadata) -> None:
        """
        Store embeddings for schema metadata.
        
        Args:
            schema: Schema metadata to create embeddings for.
        """
        pass
    
    @abstractmethod
    def find_similar_queries(self, query: str, limit: int = 5) -> List[SimilarQuery]:
        """
        Find similar queries using vector search.
        
        Args:
            query: Query to find similarities for.
            limit: Maximum number of similar queries to return.
            
        Returns:
            List of similar queries with similarity scores.
        """
        pass
    
    @abstractmethod
    def get_relevant_tables(self, query: str) -> List[str]:
        """
        Get relevant table names for a query using embeddings.
        
        Args:
            query: Natural language query.
            
        Returns:
            List of relevant table names.
        """
        pass


class CacheInterface(ABC):
    """Interface for caching operations."""
    
    @abstractmethod
    def get(self, key: str) -> Optional[Any]:
        """
        Get value from cache.
        
        Args:
            key: Cache key.
            
        Returns:
            Cached value or None if not found.
        """
        pass
    
    @abstractmethod
    def set(self, key: str, value: Any, ttl: Optional[int] = None) -> None:
        """
        Set value in cache.
        
        Args:
            key: Cache key.
            value: Value to cache.
            ttl: Time to live in seconds.
        """
        pass
    
    @abstractmethod
    def delete(self, key: str) -> None:
        """
        Delete value from cache.
        
        Args:
            key: Cache key to delete.
        """
        pass
    
    @abstractmethod
    def clear(self) -> None:
        """Clear all cached values."""
        pass


class ErrorHandlerInterface(ABC):
    """Interface for error handling operations."""
    
    @abstractmethod
    def handle_schema_error(self, error: Exception) -> Optional[SchemaMetadata]:
        """
        Handle schema-related errors.
        
        Args:
            error: Exception that occurred.
            
        Returns:
            Fallback schema metadata or None.
        """
        pass
    
    @abstractmethod
    def handle_llm_error(self, error: Exception) -> str:
        """
        Handle LLM API errors.
        
        Args:
            error: Exception that occurred.
            
        Returns:
            Fallback response or error message.
        """
        pass
    
    @abstractmethod
    def handle_sql_error(self, error: Exception) -> SQLResult:
        """
        Handle SQL generation errors.
        
        Args:
            error: Exception that occurred.
            
        Returns:
            Error SQL result.
        """
        pass
    
    @abstractmethod
    def suggest_query_fix(self, error: str, query: str) -> str:
        """
        Suggest fixes for query errors.
        
        Args:
            error: Error message.
            query: Original query that failed.
            
        Returns:
            Suggested fix or improvement.
        """
        pass