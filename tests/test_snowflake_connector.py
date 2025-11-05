"""
Unit tests for Snowflake connector components.

This module tests the Snowflake connection utilities including
connection pooling, error handling, and query execution.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
import pandas as pd
from datetime import datetime

from services.models import ConnectionConfig, QueryResult
from services.snowflake_connector import (
    SnowflakeConnector, SnowflakeConnectionError, SnowflakeQueryError,
    SnowflakeConnectionManager
)


class TestSnowflakeConnector:
    """Test cases for SnowflakeConnector class."""
    
    @pytest.fixture
    def connection_config(self):
        """Create a test connection configuration."""
        return ConnectionConfig(
            account='test_account',
            user='test_user',
            password='test_password',
            warehouse='test_warehouse',
            database='test_database',
            schema='test_schema',
            role='test_role'
        )
    
    @pytest.fixture
    def mock_snowflake_connection(self):
        """Create a mock Snowflake connection."""
        mock_conn = Mock()
        mock_cursor = Mock()
        mock_conn.cursor.return_value = mock_cursor
        return mock_conn, mock_cursor
    
    def test_build_connection_params(self, connection_config):
        """Test connection parameter building."""
        connector = SnowflakeConnector(connection_config)
        params = connector._build_connection_params()
        
        assert params['account'] == 'test_account'
        assert params['user'] == 'test_user'
        assert params['password'] == 'test_password'
        assert params['warehouse'] == 'test_warehouse'
        assert params['database'] == 'test_database'
        assert params['schema'] == 'test_schema'
        assert params['role'] == 'test_role'
        assert params['client_session_keep_alive'] is True
        assert params['autocommit'] is True
    
    def test_build_connection_params_no_role(self):
        """Test connection parameter building without role."""
        config = ConnectionConfig(
            account='test_account',
            user='test_user',
            password='test_password',
            warehouse='test_warehouse',
            database='test_database',
            schema='test_schema'
        )
        
        connector = SnowflakeConnector(config)
        params = connector._build_connection_params()
        
        assert 'role' not in params
    
    @patch('services.snowflake_connector.snowflake.connector.connect')
    def test_create_connection_success(self, mock_connect, connection_config):
        """Test successful connection creation."""
        mock_connection = Mock()
        mock_connect.return_value = mock_connection
        
        connector = SnowflakeConnector(connection_config)
        connection = connector._create_connection()
        
        assert connection == mock_connection
        mock_connect.assert_called_once()
    
    @patch('services.snowflake_connector.snowflake.connector.connect')
    def test_create_connection_failure(self, mock_connect, connection_config):
        """Test connection creation failure."""
        from snowflake.connector.errors import DatabaseError
        
        mock_connect.side_effect = DatabaseError("Connection failed")
        
        connector = SnowflakeConnector(connection_config)
        
        with pytest.raises(SnowflakeConnectionError, match="Connection failed"):
            connector._create_connection()
    
    def test_test_connection_health_success(self, connection_config):
        """Test connection health check success."""
        mock_connection = Mock()
        mock_cursor = Mock()
        mock_connection.cursor.return_value = mock_cursor
        
        connector = SnowflakeConnector(connection_config)
        
        result = connector._test_connection_health(mock_connection)
        
        assert result is True
        mock_cursor.execute.assert_called_once_with("SELECT 1")
        mock_cursor.fetchone.assert_called_once()
        mock_cursor.close.assert_called_once()
    
    def test_test_connection_health_failure(self, connection_config):
        """Test connection health check failure."""
        mock_connection = Mock()
        mock_connection.cursor.side_effect = Exception("Connection lost")
        
        connector = SnowflakeConnector(connection_config)
        
        result = connector._test_connection_health(mock_connection)
        
        assert result is False
    
    @patch('services.snowflake_connector.SnowflakeConnector._create_connection')
    def test_get_pooled_connection_empty_pool(self, mock_create, connection_config):
        """Test getting connection from empty pool."""
        mock_connection = Mock()
        mock_create.return_value = mock_connection
        
        connector = SnowflakeConnector(connection_config)
        
        connection = connector._get_pooled_connection()
        
        assert connection == mock_connection
        mock_create.assert_called_once()
    
    @patch('services.snowflake_connector.SnowflakeConnector._test_connection_health')
    def test_get_pooled_connection_healthy_pool(self, mock_health_check, connection_config):
        """Test getting connection from pool with healthy connection."""
        mock_connection = Mock()
        mock_health_check.return_value = True
        
        connector = SnowflakeConnector(connection_config)
        connector._connection_pool = [mock_connection]
        
        connection = connector._get_pooled_connection()
        
        assert connection == mock_connection
        assert len(connector._connection_pool) == 0  # Connection removed from pool
        mock_health_check.assert_called_once_with(mock_connection)
    
    @patch('services.snowflake_connector.SnowflakeConnector._test_connection_health')
    @patch('services.snowflake_connector.SnowflakeConnector._create_connection')
    def test_get_pooled_connection_unhealthy_pool(self, mock_create, mock_health_check, connection_config):
        """Test getting connection from pool with unhealthy connection."""
        old_connection = Mock()
        new_connection = Mock()
        mock_health_check.return_value = False
        mock_create.return_value = new_connection
        
        connector = SnowflakeConnector(connection_config)
        connector._connection_pool = [old_connection]
        
        connection = connector._get_pooled_connection()
        
        assert connection == new_connection
        mock_health_check.assert_called_once_with(old_connection)
        mock_create.assert_called_once()
    
    @patch('services.snowflake_connector.SnowflakeConnector._create_connection')
    def test_test_connection_success(self, mock_create, connection_config):
        """Test successful connection test."""
        mock_connection = Mock()
        mock_cursor = Mock()
        mock_cursor.fetchone.return_value = ['8.0.0']
        mock_connection.cursor.return_value = mock_cursor
        mock_create.return_value = mock_connection
        
        connector = SnowflakeConnector(connection_config)
        
        with patch.object(connector, 'get_connection') as mock_get_conn:
            mock_get_conn.return_value.__enter__.return_value = mock_connection
            
            result = connector.test_connection()
        
        assert result is True
        mock_cursor.execute.assert_called_with("SELECT CURRENT_VERSION()")
    
    @patch('services.snowflake_connector.SnowflakeConnector._create_connection')
    def test_test_connection_failure(self, mock_create, connection_config):
        """Test connection test failure."""
        mock_create.side_effect = Exception("Connection failed")
        
        connector = SnowflakeConnector(connection_config)
        
        result = connector.test_connection()
        
        assert result is False
    
    def test_execute_query_success(self, connection_config):
        """Test successful query execution."""
        mock_connection = Mock()
        mock_cursor = Mock()
        
        # Mock query results
        mock_results = [
            {'id': 1, 'name': 'John'},
            {'id': 2, 'name': 'Jane'}
        ]
        mock_cursor.fetchall.return_value = mock_results
        mock_connection.cursor.return_value = mock_cursor
        
        connector = SnowflakeConnector(connection_config)
        
        with patch.object(connector, 'get_connection') as mock_get_conn:
            mock_get_conn.return_value.__enter__.return_value = mock_connection
            
            result = connector.execute_query("SELECT * FROM users")
        
        assert result.success is True
        assert result.row_count == 2
        assert len(result.data) == 2
        assert result.error is None
        mock_cursor.execute.assert_called_once_with("SELECT * FROM users")
    
    def test_execute_query_sql_error(self, connection_config):
        """Test query execution with SQL error."""
        from snowflake.connector.errors import ProgrammingError
        
        mock_connection = Mock()
        mock_cursor = Mock()
        mock_cursor.execute.side_effect = ProgrammingError("Invalid SQL")
        mock_connection.cursor.return_value = mock_cursor
        
        connector = SnowflakeConnector(connection_config)
        
        with patch.object(connector, 'get_connection') as mock_get_conn:
            mock_get_conn.return_value.__enter__.return_value = mock_connection
            
            result = connector.execute_query("INVALID SQL")
        
        assert result.success is False
        assert "SQL execution error" in result.error
        assert result.data is None
    
    def test_execute_query_connection_error(self, connection_config):
        """Test query execution with connection error."""
        from snowflake.connector.errors import DatabaseError
        
        mock_connection = Mock()
        mock_cursor = Mock()
        mock_cursor.execute.side_effect = DatabaseError("Connection lost")
        mock_connection.cursor.return_value = mock_cursor
        
        connector = SnowflakeConnector(connection_config)
        
        with patch.object(connector, 'get_connection') as mock_get_conn:
            mock_get_conn.return_value.__enter__.return_value = mock_connection
            
            result = connector.execute_query("SELECT 1")
        
        assert result.success is False
        assert "Database connection error" in result.error
    
    @patch('time.sleep')
    def test_execute_query_with_retry_success_after_failure(self, mock_sleep, connection_config):
        """Test query execution with retry succeeding after initial failure."""
        connector = SnowflakeConnector(connection_config)
        
        # First call fails, second succeeds
        failed_result = QueryResult(
            sql="SELECT 1",
            success=False,
            error="Temporary failure"
        )
        
        success_result = QueryResult(
            sql="SELECT 1",
            success=True,
            data=pd.DataFrame([{'result': 1}])
        )
        
        with patch.object(connector, 'execute_query', side_effect=[failed_result, success_result]):
            result = connector.execute_query_with_retry("SELECT 1", max_retries=2)
        
        assert result.success is True
        mock_sleep.assert_called_once()  # Should have slept between retries
    
    @patch('time.sleep')
    def test_execute_query_with_retry_all_failures(self, mock_sleep, connection_config):
        """Test query execution with retry when all attempts fail."""
        connector = SnowflakeConnector(connection_config)
        
        failed_result = QueryResult(
            sql="SELECT 1",
            success=False,
            error="Persistent failure"
        )
        
        with patch.object(connector, 'execute_query', return_value=failed_result):
            result = connector.execute_query_with_retry("SELECT 1", max_retries=2)
        
        assert result.success is False
        assert "Query failed after 3 attempts" in result.error
        assert mock_sleep.call_count == 2  # Should have slept between retries
    
    def test_get_connection_info(self, connection_config):
        """Test getting connection information."""
        connector = SnowflakeConnector(connection_config)
        
        info = connector.get_connection_info()
        
        assert info['account'] == 'test_account'
        assert info['user'] == 'test_user'
        assert info['database'] == 'test_database'
        assert info['schema'] == 'test_schema'
        assert 'password' not in info  # Should not expose password
        assert 'pool_size' in info
        assert 'active_connections' in info
    
    def test_close_all_connections(self, connection_config):
        """Test closing all connections in pool."""
        mock_conn1 = Mock()
        mock_conn2 = Mock()
        
        connector = SnowflakeConnector(connection_config)
        connector._connection_pool = [mock_conn1, mock_conn2]
        
        connector.close_all_connections()
        
        assert len(connector._connection_pool) == 0
        mock_conn1.close.assert_called_once()
        mock_conn2.close.assert_called_once()


class TestSnowflakeConnectionManager:
    """Test cases for SnowflakeConnectionManager class."""
    
    @pytest.fixture
    def connection_manager(self):
        """Create a connection manager for testing."""
        return SnowflakeConnectionManager()
    
    @pytest.fixture
    def connection_config(self):
        """Create a test connection configuration."""
        return ConnectionConfig(
            account='test_account',
            user='test_user',
            password='test_password',
            warehouse='test_warehouse',
            database='test_database',
            schema='test_schema'
        )
    
    @patch('services.snowflake_connector.SnowflakeConnector')
    def test_get_connector_new(self, mock_connector_class, connection_manager, connection_config):
        """Test getting a new connector."""
        mock_connector = Mock()
        mock_connector_class.return_value = mock_connector
        
        connector = connection_manager.get_connector(connection_config)
        
        assert connector == mock_connector
        mock_connector_class.assert_called_once_with(connection_config, 5)
    
    @patch('services.snowflake_connector.SnowflakeConnector')
    def test_get_connector_existing(self, mock_connector_class, connection_manager, connection_config):
        """Test getting an existing connector."""
        mock_connector = Mock()
        mock_connector_class.return_value = mock_connector
        
        # Get connector twice
        connector1 = connection_manager.get_connector(connection_config)
        connector2 = connection_manager.get_connector(connection_config)
        
        # Should return the same instance
        assert connector1 == connector2
        # Should only create once
        mock_connector_class.assert_called_once()
    
    def test_test_all_connections(self, connection_manager):
        """Test testing all managed connections."""
        mock_connector1 = Mock()
        mock_connector1.test_connection.return_value = True
        mock_connector2 = Mock()
        mock_connector2.test_connection.return_value = False
        
        connection_manager._connectors = {
            'conn1': mock_connector1,
            'conn2': mock_connector2
        }
        
        results = connection_manager.test_all_connections()
        
        assert results['conn1'] is True
        assert results['conn2'] is False
    
    def test_close_all_connections(self, connection_manager):
        """Test closing all managed connections."""
        mock_connector1 = Mock()
        mock_connector2 = Mock()
        
        connection_manager._connectors = {
            'conn1': mock_connector1,
            'conn2': mock_connector2
        }
        
        connection_manager.close_all_connections()
        
        assert len(connection_manager._connectors) == 0
        mock_connector1.close_all_connections.assert_called_once()
        mock_connector2.close_all_connections.assert_called_once()
    
    def test_get_connection_status(self, connection_manager):
        """Test getting connection status."""
        mock_connector = Mock()
        mock_connector.get_connection_info.return_value = {
            'account': 'test_account',
            'database': 'test_db'
        }
        
        connection_manager._connectors = {'conn1': mock_connector}
        
        status = connection_manager.get_connection_status()
        
        assert 'conn1' in status
        assert status['conn1']['account'] == 'test_account'


class TestConnectionErrorHandling:
    """Test cases for connection error handling."""
    
    def test_snowflake_connection_error(self):
        """Test SnowflakeConnectionError exception."""
        error = SnowflakeConnectionError("Connection failed")
        assert str(error) == "Connection failed"
    
    def test_snowflake_query_error(self):
        """Test SnowflakeQueryError exception."""
        error = SnowflakeQueryError("Query failed")
        assert str(error) == "Query failed"


# Integration test fixtures
@pytest.fixture
def integration_connection_config():
    """Create connection config for integration tests."""
    return ConnectionConfig(
        account='test_account.region',
        user='integration_user',
        password='integration_password',
        warehouse='COMPUTE_WH',
        database='TEST_DB',
        schema='PUBLIC'
    )


class TestSnowflakeConnectorIntegration:
    """Integration tests for Snowflake connector."""
    
    @pytest.mark.integration
    def test_full_connection_workflow(self, integration_connection_config):
        """Test full connection workflow (requires actual Snowflake access)."""
        # This test would require actual Snowflake credentials
        # For CI/CD, this would be skipped unless integration flag is set
        pytest.skip("Integration test requires actual Snowflake connection")
    
    def test_mock_integration_workflow(self):
        """Test integration workflow with mocks."""
        config = ConnectionConfig(
            account='test_account',
            user='test_user',
            password='test_password',
            warehouse='test_warehouse',
            database='test_database',
            schema='test_schema'
        )
        
        with patch('services.snowflake_connector.snowflake.connector.connect') as mock_connect:
            mock_connection = Mock()
            mock_cursor = Mock()
            mock_cursor.fetchall.return_value = [{'COUNT': 5}]
            mock_connection.cursor.return_value = mock_cursor
            mock_connect.return_value = mock_connection
            
            connector = SnowflakeConnector(config)
            
            # Test connection
            assert connector.test_connection() is True
            
            # Execute query
            result = connector.execute_query("SELECT COUNT(*) as COUNT FROM test_table")
            assert result.success is True
            assert result.row_count == 1