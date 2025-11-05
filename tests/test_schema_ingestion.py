"""
Unit tests for schema ingestion components.

This module tests the schema metadata extraction functionality
including table discovery, column extraction, and relationship mapping.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
import pandas as pd
from datetime import datetime

from services.models import (
    ConnectionConfig, SchemaMetadata, Table, Column, 
    ForeignKey, Relationship, QueryResult
)
from etl.schema_ingestion_v8 import (
    SnowflakeSchemaManager, SchemaIngestionConfig, SchemaCache
)
from services.snowflake_connector import SnowflakeConnector


class TestSchemaCache:
    """Test cases for SchemaCache class."""
    
    def test_cache_set_and_get(self):
        """Test basic cache set and get operations."""
        cache = SchemaCache()
        test_data = {"test": "data"}
        
        cache.set("test_key", test_data, ttl_hours=1)
        result = cache.get("test_key")
        
        assert result == test_data
    
    def test_cache_miss(self):
        """Test cache miss returns None."""
        cache = SchemaCache()
        result = cache.get("nonexistent_key")
        
        assert result is None
    
    def test_cache_expiry(self):
        """Test cache expiry functionality."""
        cache = SchemaCache()
        test_data = {"test": "data"}
        
        # Mock datetime to simulate expiry
        with patch('etl.schema_ingestion_v8.datetime') as mock_datetime:
            # Set initial time
            initial_time = datetime(2023, 1, 1, 12, 0, 0)
            mock_datetime.now.return_value = initial_time
            mock_datetime.fromisoformat.return_value = initial_time
            
            cache.set("test_key", test_data, ttl_hours=1)
            
            # Simulate time passing (2 hours later)
            expired_time = datetime(2023, 1, 1, 14, 0, 0)
            mock_datetime.now.return_value = expired_time
            
            result = cache.get("test_key")
            assert result is None
    
    def test_cache_clear(self):
        """Test cache clear functionality."""
        cache = SchemaCache()
        cache.set("key1", "data1")
        cache.set("key2", "data2")
        
        cache.clear()
        
        assert cache.get("key1") is None
        assert cache.get("key2") is None


class TestSnowflakeSchemaManager:
    """Test cases for SnowflakeSchemaManager class."""
    
    @pytest.fixture
    def mock_connector(self):
        """Create a mock Snowflake connector."""
        connector = Mock(spec=SnowflakeConnector)
        connector.get_connection_info.return_value = {
            'database': 'TEST_DB',
            'schema': 'TEST_SCHEMA',
            'account': 'test_account',
            'user': 'test_user',
            'warehouse': 'test_warehouse'
        }
        return connector
    
    @pytest.fixture
    def schema_manager(self, mock_connector):
        """Create a schema manager with mock connector."""
        config = SchemaIngestionConfig(
            include_system_tables=False,
            include_views=True,
            max_tables_per_schema=10
        )
        return SnowflakeSchemaManager(mock_connector, config)
    
    def test_extract_tables_success(self, schema_manager, mock_connector):
        """Test successful table extraction."""
        # Mock table query result
        table_data = pd.DataFrame([
            {'TABLE_NAME': 'users', 'TABLE_TYPE': 'BASE TABLE', 'TABLE_COMMENT': 'User data'},
            {'TABLE_NAME': 'orders', 'TABLE_TYPE': 'BASE TABLE', 'TABLE_COMMENT': 'Order information'}
        ])
        
        # Mock column query results
        users_columns = pd.DataFrame([
            {'COLUMN_NAME': 'id', 'DATA_TYPE': 'NUMBER', 'IS_NULLABLE': 'NO', 'COLUMN_COMMENT': 'User ID'},
            {'COLUMN_NAME': 'name', 'DATA_TYPE': 'VARCHAR', 'IS_NULLABLE': 'YES', 'COLUMN_COMMENT': 'User name'}
        ])
        
        orders_columns = pd.DataFrame([
            {'COLUMN_NAME': 'id', 'DATA_TYPE': 'NUMBER', 'IS_NULLABLE': 'NO', 'COLUMN_COMMENT': 'Order ID'},
            {'COLUMN_NAME': 'user_id', 'DATA_TYPE': 'NUMBER', 'IS_NULLABLE': 'NO', 'COLUMN_COMMENT': 'User reference'}
        ])
        
        # Mock primary key results
        pk_data = pd.DataFrame([
            {'COLUMN_NAME': 'id'}
        ])
        
        # Mock foreign key results (empty for this test)
        fk_data = pd.DataFrame()
        
        # Set up mock responses
        def mock_execute_query(sql):
            if 'information_schema.tables' in sql:
                return QueryResult(sql=sql, data=table_data, success=True)
            elif 'information_schema.columns' in sql and 'users' in sql:
                return QueryResult(sql=sql, data=users_columns, success=True)
            elif 'information_schema.columns' in sql and 'orders' in sql:
                return QueryResult(sql=sql, data=orders_columns, success=True)
            elif 'table_constraints' in sql and 'PRIMARY KEY' in sql:
                return QueryResult(sql=sql, data=pk_data, success=True)
            elif 'table_constraints' in sql and 'FOREIGN KEY' in sql:
                return QueryResult(sql=sql, data=fk_data, success=True)
            else:
                return QueryResult(sql=sql, data=pd.DataFrame(), success=True)
        
        mock_connector.execute_query.side_effect = mock_execute_query
        
        # Test table extraction
        tables = schema_manager._extract_tables(mock_connector)
        
        assert len(tables) == 2
        assert tables[0].name == 'users'
        assert tables[1].name == 'orders'
        assert len(tables[0].columns) == 2
        assert len(tables[1].columns) == 2
    
    def test_extract_columns_success(self, schema_manager, mock_connector):
        """Test successful column extraction."""
        column_data = pd.DataFrame([
            {
                'COLUMN_NAME': 'id',
                'DATA_TYPE': 'NUMBER(38,0)',
                'IS_NULLABLE': 'NO',
                'COLUMN_COMMENT': 'Primary key'
            },
            {
                'COLUMN_NAME': 'email',
                'DATA_TYPE': 'VARCHAR(255)',
                'IS_NULLABLE': 'YES',
                'COLUMN_COMMENT': 'Email address'
            }
        ])
        
        mock_connector.execute_query.return_value = QueryResult(
            sql="test", data=column_data, success=True
        )
        
        columns = schema_manager._extract_columns(mock_connector, 'test_table')
        
        assert len(columns) == 2
        assert columns[0].name == 'id'
        assert columns[0].data_type == 'NUMBER(38,0)'
        assert not columns[0].nullable
        assert columns[1].name == 'email'
        assert columns[1].nullable
    
    def test_extract_primary_keys_success(self, schema_manager, mock_connector):
        """Test successful primary key extraction."""
        pk_data = pd.DataFrame([
            {'COLUMN_NAME': 'id'},
            {'COLUMN_NAME': 'tenant_id'}
        ])
        
        mock_connector.execute_query.return_value = QueryResult(
            sql="test", data=pk_data, success=True
        )
        
        primary_keys = schema_manager._extract_primary_keys(mock_connector, 'test_table')
        
        assert len(primary_keys) == 2
        assert 'id' in primary_keys
        assert 'tenant_id' in primary_keys
    
    def test_extract_foreign_keys_success(self, schema_manager, mock_connector):
        """Test successful foreign key extraction."""
        fk_data = pd.DataFrame([
            {
                'COLUMN_NAME': 'user_id',
                'REFERENCED_TABLE': 'users',
                'REFERENCED_COLUMN': 'id'
            },
            {
                'COLUMN_NAME': 'product_id',
                'REFERENCED_TABLE': 'products',
                'REFERENCED_COLUMN': 'id'
            }
        ])
        
        mock_connector.execute_query.return_value = QueryResult(
            sql="test", data=fk_data, success=True
        )
        
        foreign_keys = schema_manager._extract_foreign_keys(mock_connector, 'test_table')
        
        assert len(foreign_keys) == 2
        assert foreign_keys[0].column == 'user_id'
        assert foreign_keys[0].referenced_table == 'users'
        assert foreign_keys[0].referenced_column == 'id'
    
    def test_extract_relationships_success(self, schema_manager):
        """Test relationship extraction from tables."""
        # Create test tables with foreign keys
        users_table = Table(
            name='users',
            columns=[Column('id', 'NUMBER', False)],
            primary_keys=['id'],
            foreign_keys=[]
        )
        
        orders_table = Table(
            name='orders',
            columns=[
                Column('id', 'NUMBER', False),
                Column('user_id', 'NUMBER', False)
            ],
            primary_keys=['id'],
            foreign_keys=[
                ForeignKey('user_id', 'users', 'id')
            ]
        )
        
        tables = [users_table, orders_table]
        relationships = schema_manager._extract_relationships(None, tables)
        
        assert len(relationships) == 1
        assert relationships[0].from_table == 'orders'
        assert relationships[0].from_column == 'user_id'
        assert relationships[0].to_table == 'users'
        assert relationships[0].to_column == 'id'
    
    def test_get_schema_context_relevant_tables(self, schema_manager):
        """Test schema context generation with relevant tables."""
        # Create test schema
        users_table = Table(
            name='users',
            columns=[
                Column('id', 'NUMBER', False, 'User identifier'),
                Column('email', 'VARCHAR', True, 'User email address')
            ],
            description='User account information'
        )
        
        products_table = Table(
            name='products',
            columns=[
                Column('id', 'NUMBER', False, 'Product identifier'),
                Column('name', 'VARCHAR', False, 'Product name')
            ],
            description='Product catalog'
        )
        
        schema = SchemaMetadata(
            database='TEST_DB',
            schema='TEST_SCHEMA',
            tables=[users_table, products_table],
            relationships=[],
            last_updated=datetime.now()
        )
        
        # Test query that should match users table
        context = schema_manager.get_schema_context('show me all users', schema)
        
        assert len(context.relevant_tables) == 1
        assert context.relevant_tables[0].name == 'users'
    
    def test_get_table_sample_data_success(self, schema_manager, mock_connector):
        """Test successful sample data retrieval."""
        sample_data = pd.DataFrame([
            {'id': 1, 'name': 'John', 'email': 'john@example.com'},
            {'id': 2, 'name': 'Jane', 'email': 'jane@example.com'}
        ])
        
        mock_connector.execute_query.return_value = QueryResult(
            sql="SELECT * FROM test_table LIMIT 5",
            data=sample_data,
            success=True
        )
        
        result = schema_manager.get_table_sample_data('test_table', limit=5)
        
        assert result is not None
        assert result['table_name'] == 'test_table'
        assert result['row_count'] == 2
        assert len(result['sample_rows']) == 2
    
    def test_get_table_sample_data_failure(self, schema_manager, mock_connector):
        """Test sample data retrieval failure."""
        mock_connector.execute_query.return_value = QueryResult(
            sql="SELECT * FROM test_table LIMIT 5",
            data=None,
            success=False,
            error="Table not found"
        )
        
        result = schema_manager.get_table_sample_data('test_table')
        
        assert result is None
    
    def test_export_schema_metadata_json(self, schema_manager):
        """Test schema metadata export to JSON."""
        # Create test schema
        table = Table(
            name='test_table',
            columns=[Column('id', 'NUMBER', False, 'ID column')],
            description='Test table',
            primary_keys=['id'],
            foreign_keys=[]
        )
        
        schema = SchemaMetadata(
            database='TEST_DB',
            schema='TEST_SCHEMA',
            tables=[table],
            relationships=[],
            last_updated=datetime(2023, 1, 1, 12, 0, 0)
        )
        
        json_export = schema_manager.export_schema_metadata(schema, 'json')
        
        assert '"database": "TEST_DB"' in json_export
        assert '"schema": "TEST_SCHEMA"' in json_export
        assert '"test_table"' in json_export
    
    def test_export_schema_metadata_unsupported_format(self, schema_manager):
        """Test schema metadata export with unsupported format."""
        schema = SchemaMetadata(
            database='TEST_DB',
            schema='TEST_SCHEMA',
            tables=[],
            relationships=[],
            last_updated=datetime.now()
        )
        
        with pytest.raises(ValueError, match="Unsupported export format"):
            schema_manager.export_schema_metadata(schema, 'xml')
    
    @patch('etl.schema_ingestion_v8.SnowflakeSchemaManager._extract_tables')
    @patch('etl.schema_ingestion_v8.SnowflakeSchemaManager._extract_relationships')
    def test_ingest_schema_with_cache(self, mock_extract_relationships, 
                                    mock_extract_tables, schema_manager, mock_connector):
        """Test schema ingestion with caching."""
        # Setup mocks
        test_tables = [Table('test_table', [], description='Test')]
        test_relationships = []
        
        mock_extract_tables.return_value = test_tables
        mock_extract_relationships.return_value = test_relationships
        
        # First call should extract from database
        schema1 = schema_manager.ingest_schema()
        
        # Second call should use cache
        schema2 = schema_manager.ingest_schema()
        
        # Verify extraction was called only once
        assert mock_extract_tables.call_count == 1
        assert mock_extract_relationships.call_count == 1
        
        # Verify both schemas are identical
        assert schema1.database == schema2.database
        assert len(schema1.tables) == len(schema2.tables)
    
    def test_refresh_schema_cache_force(self, schema_manager, mock_connector):
        """Test forced schema cache refresh."""
        with patch.object(schema_manager, 'ingest_schema') as mock_ingest:
            test_schema = SchemaMetadata(
                database='TEST_DB',
                schema='TEST_SCHEMA',
                tables=[],
                relationships=[],
                last_updated=datetime.now()
            )
            mock_ingest.return_value = test_schema
            
            # Test forced refresh
            result = schema_manager.refresh_schema_cache(force=True)
            
            assert result == test_schema
            mock_ingest.assert_called_once()


class TestSchemaIngestionConfig:
    """Test cases for SchemaIngestionConfig."""
    
    def test_default_config(self):
        """Test default configuration values."""
        config = SchemaIngestionConfig()
        
        assert not config.include_system_tables
        assert config.include_views
        assert not config.include_external_tables
        assert config.max_tables_per_schema is None
        assert config.cache_ttl_hours == 24
    
    def test_custom_config(self):
        """Test custom configuration values."""
        config = SchemaIngestionConfig(
            include_system_tables=True,
            include_views=False,
            include_external_tables=True,
            max_tables_per_schema=50,
            cache_ttl_hours=12
        )
        
        assert config.include_system_tables
        assert not config.include_views
        assert config.include_external_tables
        assert config.max_tables_per_schema == 50
        assert config.cache_ttl_hours == 12


# Integration test fixtures and helpers
@pytest.fixture
def sample_connection_config():
    """Create a sample connection configuration for testing."""
    return ConnectionConfig(
        account='test_account',
        user='test_user',
        password='test_password',
        warehouse='test_warehouse',
        database='test_database',
        schema='test_schema'
    )


@pytest.fixture
def sample_schema_metadata():
    """Create sample schema metadata for testing."""
    users_table = Table(
        name='users',
        columns=[
            Column('id', 'NUMBER(38,0)', False, 'User ID'),
            Column('email', 'VARCHAR(255)', True, 'Email address'),
            Column('created_at', 'TIMESTAMP_NTZ', False, 'Creation timestamp')
        ],
        description='User account information',
        primary_keys=['id'],
        foreign_keys=[]
    )
    
    orders_table = Table(
        name='orders',
        columns=[
            Column('id', 'NUMBER(38,0)', False, 'Order ID'),
            Column('user_id', 'NUMBER(38,0)', False, 'User reference'),
            Column('total', 'NUMBER(10,2)', False, 'Order total')
        ],
        description='Customer orders',
        primary_keys=['id'],
        foreign_keys=[
            ForeignKey('user_id', 'users', 'id')
        ]
    )
    
    relationships = [
        Relationship('orders', 'user_id', 'users', 'id', 'many_to_one')
    ]
    
    return SchemaMetadata(
        database='TEST_DB',
        schema='TEST_SCHEMA',
        tables=[users_table, orders_table],
        relationships=relationships,
        last_updated=datetime.now()
    )