"""
Schema metadata extraction from Snowflake databases.

This module implements comprehensive schema ingestion including tables, columns,
data types, constraints, and relationships from Snowflake information schema.
"""

import logging
from datetime import datetime
from typing import List, Dict, Optional, Any, Set
from dataclasses import dataclass
import json

from services.models import (
    SchemaMetadata, Table, Column, ForeignKey, Relationship, 
    ConnectionConfig, SchemaContext
)
from services.interfaces import SchemaManagerInterface, CacheInterface
from services.snowflake_connector import SnowflakeConnector
from services.connection_factory import get_default_connector
from services.utils import Timer, format_execution_time


@dataclass
class SchemaIngestionConfig:
    """Configuration for schema ingestion process."""
    include_system_tables: bool = False
    include_views: bool = True
    include_external_tables: bool = False
    max_tables_per_schema: Optional[int] = None
    cache_ttl_hours: int = 24


class SchemaCache:
    """Simple in-memory cache for schema metadata."""
    
    def __init__(self):
        self._cache: Dict[str, Dict[str, Any]] = {}
        self.logger = logging.getLogger(__name__)
    
    def get(self, key: str) -> Optional[Any]:
        """Get cached schema metadata."""
        if key in self._cache:
            cache_entry = self._cache[key]
            # Check if cache is still valid
            cached_time = datetime.fromisoformat(cache_entry['timestamp'])
            ttl_hours = cache_entry.get('ttl_hours', 24)
            
            if (datetime.now() - cached_time).total_seconds() < ttl_hours * 3600:
                self.logger.info(f"Cache hit for schema key: {key}")
                return cache_entry['data']
            else:
                self.logger.info(f"Cache expired for schema key: {key}")
                del self._cache[key]
        
        return None
    
    def set(self, key: str, value: Any, ttl_hours: int = 24) -> None:
        """Cache schema metadata."""
        self._cache[key] = {
            'data': value,
            'timestamp': datetime.now().isoformat(),
            'ttl_hours': ttl_hours
        }
        self.logger.info(f"Cached schema data for key: {key}")
    
    def delete(self, key: str) -> None:
        """Remove cached data."""
        if key in self._cache:
            del self._cache[key]
            self.logger.info(f"Removed cached data for key: {key}")
    
    def clear(self) -> None:
        """Clear all cached data."""
        self._cache.clear()
        self.logger.info("Cleared all cached schema data")


class SnowflakeSchemaManager(SchemaManagerInterface):
    """
    Schema manager for extracting metadata from Snowflake databases.
    """
    
    def __init__(self, connector: Optional[SnowflakeConnector] = None,
                 config: Optional[SchemaIngestionConfig] = None):
        """
        Initialize schema manager.
        
        Args:
            connector: Optional Snowflake connector. If None, uses default.
            config: Optional ingestion configuration.
        """
        self.connector = connector or get_default_connector()
        self.config = config or SchemaIngestionConfig()
        self.cache = SchemaCache()
        self.logger = logging.getLogger(__name__)
    
    def ingest_schema(self, connection_config: Optional[ConnectionConfig] = None) -> SchemaMetadata:
        """
        Ingest complete schema metadata from Snowflake.
        
        Args:
            connection_config: Optional different connection config.
            
        Returns:
            Complete schema metadata.
        """
        with Timer() as timer:
            self.logger.info("Starting schema ingestion from Snowflake")
            
            # Use different connector if config provided
            connector = self.connector
            if connection_config:
                from services.connection_factory import connection_factory
                connector = connection_factory.create_snowflake_connector(connection_config)
            
            # Get connection info for cache key
            conn_info = connector.get_connection_info()
            cache_key = f"{conn_info['database']}.{conn_info['schema']}"
            
            # Check cache first
            cached_schema = self.cache.get(cache_key)
            if cached_schema:
                return cached_schema
            
            try:
                # Extract tables and their metadata
                tables = self._extract_tables(connector)
                
                # Extract relationships
                relationships = self._extract_relationships(connector, tables)
                
                # Create schema metadata
                schema_metadata = SchemaMetadata(
                    database=conn_info['database'],
                    schema=conn_info['schema'],
                    tables=tables,
                    relationships=relationships,
                    last_updated=datetime.now()
                )
                
                # Cache the result
                self.cache.set(cache_key, schema_metadata, self.config.cache_ttl_hours)
                
                execution_time = timer.elapsed_seconds
                self.logger.info(
                    f"Schema ingestion completed. "
                    f"Tables: {len(tables)}, Relationships: {len(relationships)}, "
                    f"Time: {format_execution_time(execution_time)}"
                )
                
                return schema_metadata
                
            except Exception as e:
                self.logger.error(f"Schema ingestion failed: {str(e)}")
                raise
    
    def _extract_tables(self, connector: SnowflakeConnector) -> List[Table]:
        """
        Extract table metadata from Snowflake information schema.
        
        Args:
            connector: Snowflake connector to use.
            
        Returns:
            List of Table objects with metadata.
        """
        self.logger.info("Extracting table metadata")
        
        # Build table query based on configuration
        table_types = ["'BASE TABLE'"]
        if self.config.include_views:
            table_types.append("'VIEW'")
        if self.config.include_external_tables:
            table_types.append("'EXTERNAL TABLE'")
        
        table_query = f"""
        SELECT 
            table_name,
            table_type,
            comment as table_comment
        FROM information_schema.tables 
        WHERE table_schema = CURRENT_SCHEMA()
        AND table_type IN ({', '.join(table_types)})
        ORDER BY table_name
        """
        
        if self.config.max_tables_per_schema:
            table_query += f" LIMIT {self.config.max_tables_per_schema}"
        
        # Execute table query
        result = connector.execute_query(table_query)
        if not result.success:
            raise Exception(f"Failed to extract tables: {result.error}")
        
        tables = []
        for _, row in result.data.iterrows():
            table_name = row['TABLE_NAME']
            
            # Extract columns for this table
            columns = self._extract_columns(connector, table_name)
            
            # Extract primary keys
            primary_keys = self._extract_primary_keys(connector, table_name)
            
            # Extract foreign keys
            foreign_keys = self._extract_foreign_keys(connector, table_name)
            
            table = Table(
                name=table_name,
                columns=columns,
                description=row.get('TABLE_COMMENT'),
                primary_keys=primary_keys,
                foreign_keys=foreign_keys
            )
            
            tables.append(table)
            self.logger.debug(f"Extracted table: {table_name} with {len(columns)} columns")
        
        self.logger.info(f"Extracted {len(tables)} tables")
        return tables
    
    def _extract_columns(self, connector: SnowflakeConnector, table_name: str) -> List[Column]:
        """
        Extract column metadata for a specific table.
        
        Args:
            connector: Snowflake connector to use.
            table_name: Name of the table.
            
        Returns:
            List of Column objects.
        """
        column_query = f"""
        SELECT 
            column_name,
            data_type,
            is_nullable,
            column_default,
            comment as column_comment
        FROM information_schema.columns 
        WHERE table_schema = CURRENT_SCHEMA()
        AND table_name = '{table_name}'
        ORDER BY ordinal_position
        """
        
        result = connector.execute_query(column_query)
        if not result.success:
            self.logger.warning(f"Failed to extract columns for {table_name}: {result.error}")
            return []
        
        columns = []
        for _, row in result.data.iterrows():
            column = Column(
                name=row['COLUMN_NAME'],
                data_type=row['DATA_TYPE'],
                nullable=row['IS_NULLABLE'] == 'YES',
                description=row.get('COLUMN_COMMENT')
            )
            columns.append(column)
        
        return columns
    
    def _extract_primary_keys(self, connector: SnowflakeConnector, table_name: str) -> List[str]:
        """
        Extract primary key columns for a table.
        
        Args:
            connector: Snowflake connector to use.
            table_name: Name of the table.
            
        Returns:
            List of primary key column names.
        """
        pk_query = f"""
        SELECT column_name
        FROM information_schema.table_constraints tc
        JOIN information_schema.key_column_usage kcu 
            ON tc.constraint_name = kcu.constraint_name
            AND tc.table_schema = kcu.table_schema
        WHERE tc.table_schema = CURRENT_SCHEMA()
        AND tc.table_name = '{table_name}'
        AND tc.constraint_type = 'PRIMARY KEY'
        ORDER BY kcu.ordinal_position
        """
        
        result = connector.execute_query(pk_query)
        if not result.success:
            return []
        
        return [row['COLUMN_NAME'] for _, row in result.data.iterrows()]
    
    def _extract_foreign_keys(self, connector: SnowflakeConnector, table_name: str) -> List[ForeignKey]:
        """
        Extract foreign key relationships for a table.
        
        Args:
            connector: Snowflake connector to use.
            table_name: Name of the table.
            
        Returns:
            List of ForeignKey objects.
        """
        fk_query = f"""
        SELECT 
            kcu.column_name,
            ccu.table_name as referenced_table,
            ccu.column_name as referenced_column
        FROM information_schema.table_constraints tc
        JOIN information_schema.key_column_usage kcu 
            ON tc.constraint_name = kcu.constraint_name
            AND tc.table_schema = kcu.table_schema
        JOIN information_schema.constraint_column_usage ccu 
            ON tc.constraint_name = ccu.constraint_name
            AND tc.table_schema = ccu.table_schema
        WHERE tc.table_schema = CURRENT_SCHEMA()
        AND tc.table_name = '{table_name}'
        AND tc.constraint_type = 'FOREIGN KEY'
        """
        
        result = connector.execute_query(fk_query)
        if not result.success:
            return []
        
        foreign_keys = []
        for _, row in result.data.iterrows():
            fk = ForeignKey(
                column=row['COLUMN_NAME'],
                referenced_table=row['REFERENCED_TABLE'],
                referenced_column=row['REFERENCED_COLUMN']
            )
            foreign_keys.append(fk)
        
        return foreign_keys
    
    def _extract_relationships(self, connector: SnowflakeConnector, tables: List[Table]) -> List[Relationship]:
        """
        Extract relationships between tables based on foreign keys.
        
        Args:
            connector: Snowflake connector to use.
            tables: List of tables to analyze.
            
        Returns:
            List of Relationship objects.
        """
        relationships = []
        
        for table in tables:
            for fk in table.foreign_keys:
                # Determine relationship type (simplified logic)
                relationship_type = "many_to_one"  # Default assumption
                
                relationship = Relationship(
                    from_table=table.name,
                    from_column=fk.column,
                    to_table=fk.referenced_table,
                    to_column=fk.referenced_column,
                    relationship_type=relationship_type
                )
                relationships.append(relationship)
        
        self.logger.info(f"Extracted {len(relationships)} relationships")
        return relationships
    
    def generate_descriptions(self, schema: SchemaMetadata) -> SchemaMetadata:
        """
        Generate descriptions for tables and columns using LLM.
        
        Args:
            schema: Schema metadata to enhance.
            
        Returns:
            Schema metadata with generated descriptions.
        """
        try:
            from etl.description_generator_v2 import description_generator
            
            self.logger.info("Generating descriptions for schema elements using LLM")
            
            # Collect sample data for better context
            sample_data_map = {}
            for table in schema.tables:
                sample_data = self.get_table_sample_data(table.name, limit=3)
                if sample_data:
                    sample_data_map[table.name] = sample_data['sample_rows']
            
            # Generate descriptions
            descriptions = description_generator.generate_batch_descriptions(
                schema.tables, sample_data_map
            )
            
            # Apply descriptions to schema
            enhanced_schema = description_generator.apply_descriptions_to_schema(schema, descriptions)
            
            self.logger.info("Successfully generated descriptions for schema elements")
            return enhanced_schema
            
        except Exception as e:
            self.logger.error(f"Failed to generate descriptions: {str(e)}")
            # Return original schema if description generation fails
            return schema
    
    def update_schema_cache(self, metadata: SchemaMetadata) -> None:
        """
        Update cached schema metadata.
        
        Args:
            metadata: Schema metadata to cache.
        """
        cache_key = f"{metadata.database}.{metadata.schema}"
        self.cache.set(cache_key, metadata, self.config.cache_ttl_hours)
    
    def get_schema_context(self, query: str, schema: SchemaMetadata) -> SchemaContext:
        """
        Get relevant schema context for a query.
        
        Args:
            query: Natural language query.
            schema: Complete schema metadata.
            
        Returns:
            Relevant schema context for query generation.
        """
        # Simple keyword-based table relevance (will be enhanced with vector search)
        query_lower = query.lower()
        relevant_tables = []
        
        for table in schema.tables:
            # Check if table name or description matches query keywords
            if (table.name.lower() in query_lower or 
                (table.description and any(word in table.description.lower() 
                                         for word in query_lower.split()))):
                relevant_tables.append(table)
                continue
            
            # Check column names and descriptions
            for column in table.columns:
                if (column.name.lower() in query_lower or
                    (column.description and any(word in column.description.lower() 
                                              for word in query_lower.split()))):
                    relevant_tables.append(table)
                    break
        
        # Get relevant relationships
        relevant_relationships = []
        relevant_table_names = {table.name for table in relevant_tables}
        
        for relationship in schema.relationships:
            if (relationship.from_table in relevant_table_names or 
                relationship.to_table in relevant_table_names):
                relevant_relationships.append(relationship)
        
        return SchemaContext(
            relevant_tables=relevant_tables,
            relationships=relevant_relationships,
            metadata={
                'query': query,
                'total_tables': len(schema.tables),
                'relevant_tables': len(relevant_tables)
            }
        )
    
    def get_table_sample_data(self, table_name: str, limit: int = 5) -> Optional[Dict[str, Any]]:
        """
        Get sample data from a table for better context.
        
        Args:
            table_name: Name of the table.
            limit: Number of sample rows to retrieve.
            
        Returns:
            Dictionary with sample data or None if failed.
        """
        try:
            sample_query = f"SELECT * FROM {table_name} LIMIT {limit}"
            result = self.connector.execute_query(sample_query)
            
            if result.success and not result.data.empty:
                return {
                    'table_name': table_name,
                    'sample_rows': result.data.to_dict('records'),
                    'row_count': len(result.data)
                }
        except Exception as e:
            self.logger.warning(f"Failed to get sample data for {table_name}: {str(e)}")
        
        return None
    
    def refresh_schema_cache(self, force: bool = False) -> SchemaMetadata:
        """
        Refresh schema cache by re-ingesting metadata.
        
        Args:
            force: If True, bypass cache and force re-ingestion.
            
        Returns:
            Refreshed schema metadata.
        """
        if force:
            conn_info = self.connector.get_connection_info()
            cache_key = f"{conn_info['database']}.{conn_info['schema']}"
            self.cache.delete(cache_key)
        
        return self.ingest_schema()
    
    def export_schema_metadata(self, schema: SchemaMetadata, format: str = 'json') -> str:
        """
        Export schema metadata to various formats.
        
        Args:
            schema: Schema metadata to export.
            format: Export format ('json', 'yaml', etc.).
            
        Returns:
            Exported schema as string.
        """
        if format.lower() == 'json':
            # Convert to dictionary for JSON serialization
            schema_dict = {
                'database': schema.database,
                'schema': schema.schema,
                'last_updated': schema.last_updated.isoformat(),
                'tables': [
                    {
                        'name': table.name,
                        'description': table.description,
                        'columns': [
                            {
                                'name': col.name,
                                'data_type': col.data_type,
                                'nullable': col.nullable,
                                'description': col.description
                            }
                            for col in table.columns
                        ],
                        'primary_keys': table.primary_keys,
                        'foreign_keys': [
                            {
                                'column': fk.column,
                                'referenced_table': fk.referenced_table,
                                'referenced_column': fk.referenced_column
                            }
                            for fk in table.foreign_keys
                        ]
                    }
                    for table in schema.tables
                ],
                'relationships': [
                    {
                        'from_table': rel.from_table,
                        'from_column': rel.from_column,
                        'to_table': rel.to_table,
                        'to_column': rel.to_column,
                        'relationship_type': rel.relationship_type
                    }
                    for rel in schema.relationships
                ]
            }
            
            return json.dumps(schema_dict, indent=2)
        else:
            raise ValueError(f"Unsupported export format: {format}")


# Global schema manager instance
schema_manager = SnowflakeSchemaManager()


def ingest_current_schema() -> SchemaMetadata:
    """
    Ingest schema metadata using default configuration.
    
    Returns:
        Schema metadata for current database/schema.
    """
    return schema_manager.ingest_schema()


def get_schema_context_for_query(query: str) -> SchemaContext:
    """
    Get schema context for a natural language query.
    
    Args:
        query: Natural language query.
        
    Returns:
        Relevant schema context.
    """
    schema = schema_manager.ingest_schema()
    return schema_manager.get_schema_context(query, schema)