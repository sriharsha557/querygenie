"""
Configuration management for QueryGenie application.

This module handles loading and managing configuration from environment variables,
.env files, and default settings.
"""

import os
from typing import Optional
from dotenv import load_dotenv
from services.models import ConnectionConfig, AppConfig


class ConfigManager:
    """Manages application configuration from environment variables."""
    
    def __init__(self, env_file: Optional[str] = None):
        """
        Initialize configuration manager.
        
        Args:
            env_file: Optional path to .env file. Defaults to '.env' in current directory.
        """
        if env_file is None:
            env_file = '.env'
        
        # Load environment variables from .env file if it exists
        if os.path.exists(env_file):
            load_dotenv(env_file)
    
    def get_snowflake_config(self) -> ConnectionConfig:
        """
        Get Snowflake connection configuration from environment variables.
        
        Returns:
            ConnectionConfig with Snowflake connection parameters.
            
        Raises:
            ValueError: If required environment variables are missing.
        """
        required_vars = [
            'SNOWFLAKE_ACCOUNT',
            'SNOWFLAKE_USER', 
            'SNOWFLAKE_PASSWORD',
            'SNOWFLAKE_WAREHOUSE',
            'SNOWFLAKE_DATABASE',
            'SNOWFLAKE_SCHEMA'
        ]
        
        missing_vars = [var for var in required_vars if not os.getenv(var)]
        if missing_vars:
            raise ValueError(f"Missing required environment variables: {', '.join(missing_vars)}")
        
        return ConnectionConfig(
            account=os.getenv('SNOWFLAKE_ACCOUNT'),
            user=os.getenv('SNOWFLAKE_USER'),
            password=os.getenv('SNOWFLAKE_PASSWORD'),
            warehouse=os.getenv('SNOWFLAKE_WAREHOUSE'),
            database=os.getenv('SNOWFLAKE_DATABASE'),
            schema=os.getenv('SNOWFLAKE_SCHEMA'),
            role=os.getenv('SNOWFLAKE_ROLE')
        )
    
    def get_app_config(self) -> AppConfig:
        """
        Get application configuration from environment variables.
        
        Returns:
            AppConfig with application settings.
            
        Raises:
            ValueError: If required environment variables are missing.
        """
        # Check for Groq API key first, then OpenAI
        groq_api_key = os.getenv('GROQ_API_KEY')
        openai_api_key = os.getenv('OPENAI_API_KEY')
        
        if groq_api_key:
            # Use Groq configuration
            return AppConfig(
                openai_api_key=groq_api_key,  # Store Groq key in openai_api_key field
                openai_api_base='groq',  # Special marker for Groq
                openai_api_version=None,
                model_name=os.getenv('GROQ_MODEL_NAME', 'llama3-70b-8192'),
                embedding_model='text-embedding-ada-002',  # Not used with Groq
                max_tokens=int(os.getenv('MAX_TOKENS', '2000')),
                temperature=float(os.getenv('TEMPERATURE', '0.1')),
                enable_vector_db=os.getenv('ENABLE_VECTOR_DB', 'false').lower() == 'true',
                cache_ttl_seconds=int(os.getenv('CACHE_TTL_SECONDS', '3600')),
                max_query_time_seconds=int(os.getenv('MAX_QUERY_TIME_SECONDS', '30')),
                enable_developer_mode=os.getenv('ENABLE_DEVELOPER_MODE', 'false').lower() == 'true'
            )
        elif openai_api_key:
            # Use OpenAI configuration
            return AppConfig(
                openai_api_key=openai_api_key,
                openai_api_base=os.getenv('OPENAI_API_BASE'),
                openai_api_version=os.getenv('OPENAI_API_VERSION', '2023-12-01-preview'),
                model_name=os.getenv('OPENAI_MODEL_NAME', 'gpt-4'),
                embedding_model=os.getenv('OPENAI_EMBEDDING_MODEL', 'text-embedding-ada-002'),
                max_tokens=int(os.getenv('MAX_TOKENS', '2000')),
                temperature=float(os.getenv('TEMPERATURE', '0.1')),
                enable_vector_db=os.getenv('ENABLE_VECTOR_DB', 'false').lower() == 'true',
                cache_ttl_seconds=int(os.getenv('CACHE_TTL_SECONDS', '3600')),
                max_query_time_seconds=int(os.getenv('MAX_QUERY_TIME_SECONDS', '30')),
                enable_developer_mode=os.getenv('ENABLE_DEVELOPER_MODE', 'false').lower() == 'true'
            )
        else:
            raise ValueError("Missing required environment variable: GROQ_API_KEY or OPENAI_API_KEY")
    
    def validate_config(self) -> bool:
        """
        Validate that all required configuration is available.
        
        Returns:
            True if configuration is valid, False otherwise.
        """
        try:
            self.get_snowflake_config()
            self.get_app_config()
            return True
        except ValueError:
            return False
    
    def get_config_status(self) -> dict:
        """
        Get status of configuration variables.
        
        Returns:
            Dictionary with configuration status information.
        """
        status = {
            'snowflake_configured': False,
            'openai_configured': False,
            'missing_variables': []
        }
        
        # Check Snowflake configuration
        snowflake_vars = [
            'SNOWFLAKE_ACCOUNT', 'SNOWFLAKE_USER', 'SNOWFLAKE_PASSWORD',
            'SNOWFLAKE_WAREHOUSE', 'SNOWFLAKE_DATABASE', 'SNOWFLAKE_SCHEMA'
        ]
        missing_snowflake = [var for var in snowflake_vars if not os.getenv(var)]
        
        if not missing_snowflake:
            status['snowflake_configured'] = True
        else:
            status['missing_variables'].extend(missing_snowflake)
        
        # Check OpenAI configuration
        if os.getenv('OPENAI_API_KEY'):
            status['openai_configured'] = True
        else:
            status['missing_variables'].append('OPENAI_API_KEY')
        
        return status


# Global configuration manager instance
config_manager = ConfigManager()


def get_snowflake_config() -> ConnectionConfig:
    """Get Snowflake configuration."""
    return config_manager.get_snowflake_config()


def get_app_config() -> AppConfig:
    """Get application configuration."""
    return config_manager.get_app_config()


def validate_config() -> bool:
    """Validate configuration."""
    return config_manager.validate_config()


def get_config_status() -> dict:
    """Get configuration status."""
    return config_manager.get_config_status()