"""
Connection factory for creating and managing database connections.

This module provides a factory pattern for creating database connections
with proper configuration and error handling.
"""

import logging
from typing import Optional, Dict, Any
from services.models import ConnectionConfig
from services.config import get_snowflake_config
from services.snowflake_connector import SnowflakeConnector, connection_manager


class ConnectionFactory:
    """
    Factory for creating and managing database connections.
    """
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
    
    def create_snowflake_connector(self, 
                                  connection_config: Optional[ConnectionConfig] = None,
                                  pool_size: int = 5) -> SnowflakeConnector:
        """
        Create a Snowflake connector with the given configuration.
        
        Args:
            connection_config: Optional connection configuration. 
                             If None, uses default from environment.
            pool_size: Connection pool size.
            
        Returns:
            SnowflakeConnector instance.
            
        Raises:
            ValueError: If configuration is invalid.
        """
        if connection_config is None:
            try:
                connection_config = get_snowflake_config()
            except ValueError as e:
                self.logger.error(f"Failed to get Snowflake configuration: {str(e)}")
                raise
        
        # Validate configuration
        self._validate_connection_config(connection_config)
        
        # Use connection manager to get or create connector
        return connection_manager.get_connector(connection_config, pool_size)
    
    def _validate_connection_config(self, config: ConnectionConfig) -> None:
        """
        Validate connection configuration.
        
        Args:
            config: Connection configuration to validate.
            
        Raises:
            ValueError: If configuration is invalid.
        """
        required_fields = ['account', 'user', 'password', 'warehouse', 'database', 'schema']
        missing_fields = []
        
        for field in required_fields:
            if not getattr(config, field, None):
                missing_fields.append(field)
        
        if missing_fields:
            raise ValueError(f"Missing required connection fields: {', '.join(missing_fields)}")
        
        # Validate account format (should contain region info)
        if '.' not in config.account:
            self.logger.warning(
                "Account identifier should include region (e.g., 'account.region'). "
                "Current format may cause connection issues."
            )
    
    def test_connection(self, connection_config: Optional[ConnectionConfig] = None) -> bool:
        """
        Test database connection with the given configuration.
        
        Args:
            connection_config: Optional connection configuration.
            
        Returns:
            True if connection successful, False otherwise.
        """
        try:
            connector = self.create_snowflake_connector(connection_config, pool_size=1)
            return connector.test_connection()
        except Exception as e:
            self.logger.error(f"Connection test failed: {str(e)}")
            return False
    
    def get_connection_info(self, connection_config: Optional[ConnectionConfig] = None) -> Dict[str, Any]:
        """
        Get connection information without sensitive data.
        
        Args:
            connection_config: Optional connection configuration.
            
        Returns:
            Dictionary with connection information.
        """
        if connection_config is None:
            try:
                connection_config = get_snowflake_config()
            except ValueError:
                return {'error': 'Invalid configuration'}
        
        return {
            'account': connection_config.account,
            'user': connection_config.user,
            'warehouse': connection_config.warehouse,
            'database': connection_config.database,
            'schema': connection_config.schema,
            'role': connection_config.role
        }
    
    def create_connection_from_dict(self, config_dict: Dict[str, str], 
                                   pool_size: int = 5) -> SnowflakeConnector:
        """
        Create connector from dictionary configuration.
        
        Args:
            config_dict: Dictionary with connection parameters.
            pool_size: Connection pool size.
            
        Returns:
            SnowflakeConnector instance.
        """
        connection_config = ConnectionConfig(
            account=config_dict.get('account', ''),
            user=config_dict.get('user', ''),
            password=config_dict.get('password', ''),
            warehouse=config_dict.get('warehouse', ''),
            database=config_dict.get('database', ''),
            schema=config_dict.get('schema', ''),
            role=config_dict.get('role')
        )
        
        return self.create_snowflake_connector(connection_config, pool_size)
    
    def close_all_connections(self) -> None:
        """Close all managed connections."""
        connection_manager.close_all_connections()
    
    def get_all_connection_status(self) -> Dict[str, Dict[str, Any]]:
        """
        Get status of all managed connections.
        
        Returns:
            Dictionary with all connection status information.
        """
        return connection_manager.get_connection_status()


# Global connection factory instance
connection_factory = ConnectionFactory()


def get_default_connector(pool_size: int = 5) -> SnowflakeConnector:
    """
    Get default Snowflake connector using environment configuration.
    
    Args:
        pool_size: Connection pool size.
        
    Returns:
        SnowflakeConnector instance.
    """
    return connection_factory.create_snowflake_connector(pool_size=pool_size)


def test_default_connection() -> bool:
    """
    Test default connection using environment configuration.
    
    Returns:
        True if connection successful, False otherwise.
    """
    return connection_factory.test_connection()


def get_default_connection_info() -> Dict[str, Any]:
    """
    Get default connection information.
    
    Returns:
        Dictionary with connection information.
    """
    return connection_factory.get_connection_info()