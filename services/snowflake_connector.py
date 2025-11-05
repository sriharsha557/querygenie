"""
Snowflake connection utilities with secure credential management.

This module provides connection pooling, error handling, and secure access
to Snowflake databases for the QueryGenie application.
"""

import logging
import time
from contextlib import contextmanager
from typing import Optional, Dict, Any, Generator
try:
    import snowflake.connector
    from snowflake.connector import DictCursor
    from snowflake.connector.errors import (
        DatabaseError, ProgrammingError, InterfaceError, 
        OperationalError, DataError
    )
except ImportError as e:
    import sys
    import os
    print(f"Python path: {sys.path}")
    print(f"Current working directory: {os.getcwd()}")
    print(f"Python executable: {sys.executable}")
    raise ImportError(f"Snowflake connector not found. Please install: pip install snowflake-connector-python. Error: {e}")

from services.models import ConnectionConfig, QueryResult
from services.interfaces import QueryExecutorInterface
from services.utils import Timer, format_execution_time
import pandas as pd


class SnowflakeConnectionError(Exception):
    """Custom exception for Snowflake connection errors."""
    pass


class SnowflakeQueryError(Exception):
    """Custom exception for Snowflake query errors."""
    pass


class SnowflakeConnector(QueryExecutorInterface):
    """
    Snowflake database connector with connection pooling and error handling.
    """
    
    def __init__(self, connection_config: ConnectionConfig, pool_size: int = 5):
        """
        Initialize Snowflake connector.
        
        Args:
            connection_config: Snowflake connection configuration.
            pool_size: Maximum number of connections in the pool.
        """
        self.config = connection_config
        self.pool_size = pool_size
        self._connection_pool = []
        self._pool_lock = False
        self.logger = logging.getLogger(__name__)
        
        # Connection parameters for Snowflake
        self._connection_params = self._build_connection_params()
    
    def _build_connection_params(self) -> Dict[str, Any]:
        """
        Build connection parameters from configuration.
        
        Returns:
            Dictionary of connection parameters for Snowflake.
        """
        params = {
            'account': self.config.account,
            'user': self.config.user,
            'password': self.config.password,
            'warehouse': self.config.warehouse,
            'database': self.config.database,
            'schema': self.config.schema,
            'client_session_keep_alive': True,
            'autocommit': True,
            'numpy': True  # Enable numpy support for better performance
        }
        
        if self.config.role:
            params['role'] = self.config.role
        
        return params
    
    def _create_connection(self) -> snowflake.connector.SnowflakeConnection:
        """
        Create a new Snowflake connection.
        
        Returns:
            New Snowflake connection.
            
        Raises:
            SnowflakeConnectionError: If connection fails.
        """
        try:
            self.logger.info(f"Creating new Snowflake connection to {self.config.account}")
            connection = snowflake.connector.connect(**self._connection_params)
            self.logger.info("Snowflake connection established successfully")
            return connection
        except (DatabaseError, InterfaceError, OperationalError) as e:
            self.logger.error(f"Failed to create Snowflake connection: {str(e)}")
            raise SnowflakeConnectionError(f"Connection failed: {str(e)}") from e
    
    @contextmanager
    def get_connection(self) -> Generator[snowflake.connector.SnowflakeConnection, None, None]:
        """
        Get a connection from the pool using context manager.
        
        Yields:
            Snowflake connection from the pool.
            
        Raises:
            SnowflakeConnectionError: If unable to get connection.
        """
        connection = None
        try:
            connection = self._get_pooled_connection()
            yield connection
        except Exception as e:
            self.logger.error(f"Error using connection: {str(e)}")
            if connection:
                self._close_connection(connection)
                connection = None
            raise
        finally:
            if connection:
                self._return_connection(connection)
    
    def _get_pooled_connection(self) -> snowflake.connector.SnowflakeConnection:
        """
        Get a connection from the pool or create a new one.
        
        Returns:
            Snowflake connection.
        """
        # Simple connection pooling implementation
        if self._connection_pool and not self._pool_lock:
            try:
                connection = self._connection_pool.pop()
                # Test if connection is still valid
                if self._test_connection_health(connection):
                    return connection
                else:
                    self._close_connection(connection)
            except IndexError:
                pass
        
        # Create new connection if pool is empty or connections are unhealthy
        return self._create_connection()
    
    def _return_connection(self, connection: snowflake.connector.SnowflakeConnection) -> None:
        """
        Return a connection to the pool.
        
        Args:
            connection: Connection to return to pool.
        """
        if len(self._connection_pool) < self.pool_size and not self._pool_lock:
            if self._test_connection_health(connection):
                self._connection_pool.append(connection)
            else:
                self._close_connection(connection)
        else:
            self._close_connection(connection)
    
    def _test_connection_health(self, connection: snowflake.connector.SnowflakeConnection) -> bool:
        """
        Test if a connection is still healthy.
        
        Args:
            connection: Connection to test.
            
        Returns:
            True if connection is healthy, False otherwise.
        """
        try:
            cursor = connection.cursor()
            cursor.execute("SELECT 1")
            cursor.fetchone()
            cursor.close()
            return True
        except Exception:
            return False
    
    def _close_connection(self, connection: snowflake.connector.SnowflakeConnection) -> None:
        """
        Close a connection safely.
        
        Args:
            connection: Connection to close.
        """
        try:
            connection.close()
        except Exception as e:
            self.logger.warning(f"Error closing connection: {str(e)}")
    
    def test_connection(self, connection_config: Optional[ConnectionConfig] = None) -> bool:
        """
        Test database connection.
        
        Args:
            connection_config: Optional different connection config to test.
            
        Returns:
            True if connection successful, False otherwise.
        """
        test_config = connection_config or self.config
        
        try:
            # Create temporary connector for testing
            if connection_config:
                temp_connector = SnowflakeConnector(test_config, pool_size=1)
                with temp_connector.get_connection() as conn:
                    cursor = conn.cursor()
                    cursor.execute("SELECT CURRENT_VERSION()")
                    result = cursor.fetchone()
                    cursor.close()
                    self.logger.info(f"Connection test successful. Snowflake version: {result[0]}")
                    return True
            else:
                with self.get_connection() as conn:
                    cursor = conn.cursor()
                    cursor.execute("SELECT CURRENT_VERSION()")
                    result = cursor.fetchone()
                    cursor.close()
                    self.logger.info(f"Connection test successful. Snowflake version: {result[0]}")
                    return True
        except Exception as e:
            self.logger.error(f"Connection test failed: {str(e)}")
            return False
    
    def execute_query(self, sql: str, connection_config: Optional[ConnectionConfig] = None) -> QueryResult:
        """
        Execute SQL query against Snowflake database.
        
        Args:
            sql: SQL query to execute.
            connection_config: Optional different connection config.
            
        Returns:
            Query execution results.
        """
        if connection_config and connection_config != self.config:
            # Use different connection config
            temp_connector = SnowflakeConnector(connection_config)
            return temp_connector.execute_query(sql)
        
        with Timer() as timer:
            try:
                with self.get_connection() as conn:
                    cursor = conn.cursor(DictCursor)
                    
                    self.logger.info(f"Executing query: {sql[:100]}...")
                    cursor.execute(sql)
                    
                    # Fetch results
                    results = cursor.fetchall()
                    row_count = len(results)
                    
                    # Convert to DataFrame if results exist
                    if results:
                        df = pd.DataFrame(results)
                    else:
                        df = pd.DataFrame()
                    
                    cursor.close()
                    
                    execution_time = timer.elapsed_seconds
                    self.logger.info(
                        f"Query executed successfully. "
                        f"Rows: {row_count}, Time: {format_execution_time(execution_time)}"
                    )
                    
                    return QueryResult(
                        sql=sql,
                        data=df,
                        execution_time=execution_time,
                        row_count=row_count,
                        error=None,
                        success=True
                    )
                    
            except (ProgrammingError, DataError) as e:
                error_msg = f"SQL execution error: {str(e)}"
                self.logger.error(error_msg)
                return QueryResult(
                    sql=sql,
                    data=None,
                    execution_time=timer.elapsed_seconds,
                    row_count=0,
                    error=error_msg,
                    success=False
                )
            except (DatabaseError, InterfaceError, OperationalError) as e:
                error_msg = f"Database connection error: {str(e)}"
                self.logger.error(error_msg)
                return QueryResult(
                    sql=sql,
                    data=None,
                    execution_time=timer.elapsed_seconds,
                    row_count=0,
                    error=error_msg,
                    success=False
                )
            except Exception as e:
                error_msg = f"Unexpected error: {str(e)}"
                self.logger.error(error_msg)
                return QueryResult(
                    sql=sql,
                    data=None,
                    execution_time=timer.elapsed_seconds,
                    row_count=0,
                    error=error_msg,
                    success=False
                )
    
    def execute_query_with_retry(self, sql: str, max_retries: int = 3, 
                                retry_delay: float = 1.0) -> QueryResult:
        """
        Execute query with retry logic for transient failures.
        
        Args:
            sql: SQL query to execute.
            max_retries: Maximum number of retry attempts.
            retry_delay: Delay between retries in seconds.
            
        Returns:
            Query execution results.
        """
        last_error = None
        
        for attempt in range(max_retries + 1):
            try:
                result = self.execute_query(sql)
                if result.success:
                    return result
                else:
                    last_error = result.error
                    if attempt < max_retries:
                        self.logger.warning(
                            f"Query attempt {attempt + 1} failed: {result.error}. "
                            f"Retrying in {retry_delay} seconds..."
                        )
                        time.sleep(retry_delay)
                        retry_delay *= 2  # Exponential backoff
                    
            except SnowflakeConnectionError as e:
                last_error = str(e)
                if attempt < max_retries:
                    self.logger.warning(
                        f"Connection attempt {attempt + 1} failed: {str(e)}. "
                        f"Retrying in {retry_delay} seconds..."
                    )
                    time.sleep(retry_delay)
                    retry_delay *= 2  # Exponential backoff
                else:
                    break
        
        # All retries failed
        error_msg = f"Query failed after {max_retries + 1} attempts. Last error: {last_error}"
        self.logger.error(error_msg)
        return QueryResult(
            sql=sql,
            data=None,
            execution_time=0.0,
            row_count=0,
            error=error_msg,
            success=False
        )
    
    def get_connection_info(self) -> Dict[str, Any]:
        """
        Get connection information (without sensitive data).
        
        Returns:
            Dictionary with connection information.
        """
        return {
            'account': self.config.account,
            'user': self.config.user,
            'warehouse': self.config.warehouse,
            'database': self.config.database,
            'schema': self.config.schema,
            'role': self.config.role,
            'pool_size': self.pool_size,
            'active_connections': len(self._connection_pool)
        }
    
    def close_all_connections(self) -> None:
        """Close all connections in the pool."""
        self._pool_lock = True
        try:
            while self._connection_pool:
                connection = self._connection_pool.pop()
                self._close_connection(connection)
            self.logger.info("All connections closed")
        finally:
            self._pool_lock = False
    
    def __del__(self):
        """Cleanup connections when connector is destroyed."""
        try:
            self.close_all_connections()
        except Exception:
            pass  # Ignore errors during cleanup


class SnowflakeConnectionManager:
    """
    Manager for multiple Snowflake connections and connection sharing.
    """
    
    def __init__(self):
        self._connectors: Dict[str, SnowflakeConnector] = {}
        self.logger = logging.getLogger(__name__)
    
    def get_connector(self, connection_config: ConnectionConfig, 
                     pool_size: int = 5) -> SnowflakeConnector:
        """
        Get or create a connector for the given configuration.
        
        Args:
            connection_config: Snowflake connection configuration.
            pool_size: Connection pool size.
            
        Returns:
            SnowflakeConnector instance.
        """
        # Create a unique key for the connection config
        config_key = f"{connection_config.account}_{connection_config.user}_{connection_config.database}"
        
        if config_key not in self._connectors:
            self.logger.info(f"Creating new connector for {config_key}")
            self._connectors[config_key] = SnowflakeConnector(connection_config, pool_size)
        
        return self._connectors[config_key]
    
    def test_all_connections(self) -> Dict[str, bool]:
        """
        Test all managed connections.
        
        Returns:
            Dictionary mapping connection keys to test results.
        """
        results = {}
        for key, connector in self._connectors.items():
            results[key] = connector.test_connection()
        return results
    
    def close_all_connections(self) -> None:
        """Close all managed connections."""
        for connector in self._connectors.values():
            connector.close_all_connections()
        self._connectors.clear()
        self.logger.info("All managed connections closed")
    
    def get_connection_status(self) -> Dict[str, Dict[str, Any]]:
        """
        Get status of all managed connections.
        
        Returns:
            Dictionary with connection status information.
        """
        status = {}
        for key, connector in self._connectors.items():
            status[key] = connector.get_connection_info()
        return status


# Global connection manager instance
connection_manager = SnowflakeConnectionManager()