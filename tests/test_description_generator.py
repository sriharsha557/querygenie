"""
Unit tests for LLM-powered description generation.

This module tests the description generation functionality
for database schema elements using mocked LLM responses.
"""

import pytest
from unittest.mock import Mock, patch, MagicMock
from datetime import datetime

from services.models import Table, Column, SchemaMetadata, AppConfig
from etl.description_generator_v2 import LLMDescriptionGenerator


class TestLLMDescriptionGenerator:
    """Test cases for LLMDescriptionGenerator class."""
    
    @pytest.fixture
    def mock_config(self):
        """Create a mock application configuration."""
        return AppConfig(
            openai_api_key='test_key',
            openai_api_base=None,
            model_name='gpt-4',
            max_tokens=2000,
            temperature=0.1
        )
    
    @pytest.fixture
    def description_generator(self, mock_config):
        """Create a description generator with mock configuration."""
        with patch('etl.description_generator_v2.get_app_config', return_value=mock_config):
            with patch('etl.description_generator_v2.OpenAI') as mock_openai:
                mock_client = Mock()
                mock_openai.return_value = mock_client
                
                generator = LLMDescriptionGenerator(mock_config)
                generator._client = mock_client
                
                return generator
    
    def test_initialization_standard_openai(self):
        """Test initialization with standard OpenAI configuration."""
        config = AppConfig(
            openai_api_key='test_key',
            openai_api_base=None,
            model_name='gpt-4'
        )
        
        with patch('etl.description_generator_v2.OpenAI') as mock_openai:
            mock_client = Mock()
            mock_openai.return_value = mock_client
            
            generator = LLMDescriptionGenerator(config)
            
            mock_openai.assert_called_once_with(api_key='test_key')
    
    def test_initialization_azure_openai(self):
        """Test initialization with Azure OpenAI configuration."""
        config = AppConfig(
            openai_api_key='test_key',
            openai_api_base='https://test.openai.azure.com/',
            openai_api_version='2023-12-01-preview',
            model_name='gpt-4'
        )
        
        with patch('etl.description_generator_v2.AzureOpenAI') as mock_azure_openai:
            mock_client = Mock()
            mock_azure_openai.return_value = mock_client
            
            generator = LLMDescriptionGenerator(config)
            
            mock_azure_openai.assert_called_once_with(
                api_key='test_key',
                api_version='2023-12-01-preview',
                azure_endpoint='https://test.openai.azure.com/'
            )
    
    def test_generate_table_description_success(self, description_generator):
        """Test successful table description generation."""
        # Create test table
        table = Table(
            name='users',
            columns=[
                Column('id', 'NUMBER', False, 'User ID'),
                Column('email', 'VARCHAR', True, 'Email address')
            ],
            description=None,
            primary_keys=['id'],
            foreign_keys=[]
        )
        
        # Mock LLM response
        mock_response = Mock()
        mock_response.choices = [Mock()]
        mock_response.choices[0].message.content = "Stores user account information and login credentials."
        
        description_generator._client.chat.completions.create.return_value = mock_response
        
        # Generate description
        description = description_generator.generate_table_description(table)
        
        assert description == "Stores user account information and login credentials."
        description_generator._client.chat.completions.create.assert_called_once()
    
    def test_generate_column_description_success(self, description_generator):
        """Test successful column description generation."""
        # Create test column
        column = Column('email', 'VARCHAR(255)', True, None)
        
        # Mock LLM response
        mock_response = Mock()
        mock_response.choices = [Mock()]
        mock_response.choices[0].message.content = "Email address for user communication."
        
        description_generator._client.chat.completions.create.return_value = mock_response
        
        # Generate description
        description = description_generator.generate_column_description(
            'users', column, sample_values=['john@example.com', 'jane@example.com']
        )
        
        assert description == "Email address for user communication."
    
    def test_generate_table_description_with_sample_data(self, description_generator):
        """Test table description generation with sample data."""
        table = Table(
            name='orders',
            columns=[
                Column('id', 'NUMBER', False),
                Column('total', 'DECIMAL', False)
            ]
        )
        
        sample_data = [
            {'id': 1, 'total': 99.99},
            {'id': 2, 'total': 149.50}
        ]
        
        mock_response = Mock()
        mock_response.choices = [Mock()]
        mock_response.choices[0].message.content = "Contains customer purchase orders with pricing information."
        
        description_generator._client.chat.completions.create.return_value = mock_response
        
        description = description_generator.generate_table_description(table, sample_data)
        
        assert "Contains customer purchase orders with pricing information." == description
        
        # Verify sample data was included in the prompt
        call_args = description_generator._client.chat.completions.create.call_args
        prompt = call_args[1]['messages'][1]['content']
        assert 'Sample Data:' in prompt
    
    def test_generate_batch_descriptions_success(self, description_generator):
        """Test batch description generation."""
        tables = [
            Table(
                name='users',
                columns=[Column('id', 'NUMBER', False), Column('name', 'VARCHAR', False)]
            ),
            Table(
                name='products',
                columns=[Column('id', 'NUMBER', False), Column('price', 'DECIMAL', False)]
            )
        ]
        
        # Mock LLM responses
        responses = [
            "Stores user account information.",
            "User identifier field.",
            "User's full name.",
            "Contains product catalog data.",
            "Product identifier field.",
            "Product pricing information."
        ]
        
        mock_response_objects = []
        for response_text in responses:
            mock_response = Mock()
            mock_response.choices = [Mock()]
            mock_response.choices[0].message.content = response_text
            mock_response_objects.append(mock_response)
        
        description_generator._client.chat.completions.create.side_effect = mock_response_objects
        
        # Generate batch descriptions
        results = description_generator.generate_batch_descriptions(tables)
        
        assert len(results) == 2
        assert 'users' in results
        assert 'products' in results
        assert 'table_description' in results['users']
        assert 'column_descriptions' in results['users']
    
    def test_generate_description_with_retry_success(self, description_generator):
        """Test description generation with retry on failure."""
        table = Table('test_table', [Column('id', 'NUMBER', False)])
        
        # First call fails, second succeeds
        mock_responses = [
            Exception("API rate limit exceeded"),
            Mock()
        ]
        
        success_response = Mock()
        success_response.choices = [Mock()]
        success_response.choices[0].message.content = "Test table description."
        mock_responses[1] = success_response
        
        description_generator._client.chat.completions.create.side_effect = mock_responses
        
        with patch('time.sleep'):  # Mock sleep to speed up test
            description = description_generator.generate_table_description(table)
        
        assert description == "Test table description."
        assert description_generator._client.chat.completions.create.call_count == 2
    
    def test_generate_description_all_retries_fail(self, description_generator):
        """Test description generation when all retries fail."""
        table = Table('test_table', [Column('id', 'NUMBER', False)])
        
        # All calls fail
        description_generator._client.chat.completions.create.side_effect = Exception("API error")
        
        with patch('time.sleep'):  # Mock sleep to speed up test
            description = description_generator.generate_table_description(table, max_retries=2)
        
        assert description == "Description not available"
        assert description_generator._client.chat.completions.create.call_count == 3  # Initial + 2 retries
    
    def test_clean_description_removes_prefixes(self, description_generator):
        """Test description cleaning removes common prefixes."""
        test_cases = [
            ("Description: This is a test", "This is a test."),
            ("This table stores user data", "Stores user data."),
            ("The column contains email addresses", "Contains email addresses."),
            ("this is lowercase", "This is lowercase."),
            ("Already clean description.", "Already clean description.")
        ]
        
        for input_desc, expected in test_cases:
            result = description_generator._clean_description(input_desc)
            assert result == expected
    
    def test_build_table_context_comprehensive(self, description_generator):
        """Test comprehensive table context building."""
        table = Table(
            name='user_orders',
            columns=[
                Column('id', 'NUMBER', False, 'Order ID'),
                Column('user_id', 'NUMBER', False, 'User reference'),
                Column('total', 'DECIMAL(10,2)', False, 'Order total')
            ],
            description='Existing description',
            primary_keys=['id'],
            foreign_keys=[
                Mock(column='user_id', referenced_table='users', referenced_column='id')
            ]
        )
        
        sample_data = [
            {'id': 1, 'user_id': 100, 'total': 99.99},
            {'id': 2, 'user_id': 101, 'total': 149.50}
        ]
        
        context = description_generator._build_table_context(table, sample_data)
        
        assert 'Table Name: user_orders' in context
        assert 'Number of Columns: 3' in context
        assert 'Existing Description: Existing description' in context
        assert 'Primary Keys: id' in context
        assert 'Foreign Keys:' in context
        assert 'Sample Data:' in context
        assert 'id: 1' in context
    
    def test_build_column_context_with_samples(self, description_generator):
        """Test column context building with sample values."""
        column = Column('email', 'VARCHAR(255)', True, 'Existing description')
        related_columns = [
            Column('id', 'NUMBER', False),
            Column('name', 'VARCHAR', False)
        ]
        sample_values = ['john@example.com', 'jane@example.com', None, 'bob@test.org']
        
        context = description_generator._build_column_context(
            'users', column, related_columns, sample_values
        )
        
        assert 'Table: users' in context
        assert 'Column Name: email' in context
        assert 'Data Type: VARCHAR(255)' in context
        assert 'Nullable: Yes' in context
        assert 'Existing Description: Existing description' in context
        assert 'Sample Values: john@example.com, jane@example.com, bob@test.org' in context
        assert 'Related Columns: id, name' in context
    
    def test_apply_descriptions_to_schema(self, description_generator):
        """Test applying generated descriptions to schema metadata."""
        # Create original schema
        original_table = Table(
            name='users',
            columns=[
                Column('id', 'NUMBER', False, None),
                Column('email', 'VARCHAR', True, None)
            ],
            description=None
        )
        
        original_schema = SchemaMetadata(
            database='TEST_DB',
            schema='TEST_SCHEMA',
            tables=[original_table],
            relationships=[],
            last_updated=datetime.now()
        )
        
        # Generated descriptions
        descriptions = {
            'users': {
                'table_description': 'User account information',
                'column_descriptions': {
                    'id': 'Unique user identifier',
                    'email': 'User email address'
                }
            }
        }
        
        # Apply descriptions
        updated_schema = description_generator.apply_descriptions_to_schema(
            original_schema, descriptions
        )
        
        # Verify descriptions were applied
        updated_table = updated_schema.tables[0]
        assert updated_table.description == 'User account information'
        assert updated_table.columns[0].description == 'Unique user identifier'
        assert updated_table.columns[1].description == 'User email address'
    
    def test_rate_limiting(self, description_generator):
        """Test rate limiting functionality."""
        with patch('time.time') as mock_time, patch('time.sleep') as mock_sleep:
            # Simulate rapid successive calls
            mock_time.side_effect = [0.0, 0.05, 0.1]  # Times for successive calls
            
            description_generator._rate_limit()
            description_generator._rate_limit()
            
            # Should have slept to enforce minimum interval
            mock_sleep.assert_called_once()
    
    @patch('etl.description_generator_v2.description_generator')
    def test_global_functions(self, mock_generator):
        """Test global convenience functions."""
        from etl.description_generator_v2 import generate_schema_descriptions, generate_table_description_only
        
        # Mock schema and table
        mock_schema = Mock()
        mock_table = Mock()
        
        # Mock generator methods
        mock_generator.generate_batch_descriptions.return_value = {}
        mock_generator.apply_descriptions_to_schema.return_value = mock_schema
        mock_generator.generate_table_description.return_value = "Test description"
        
        # Test global functions
        result_schema = generate_schema_descriptions(mock_schema)
        result_description = generate_table_description_only(mock_table)
        
        assert result_schema == mock_schema
        assert result_description == "Test description"
        
        mock_generator.generate_batch_descriptions.assert_called_once()
        mock_generator.apply_descriptions_to_schema.assert_called_once()
        mock_generator.generate_table_description.assert_called_once()


class TestDescriptionGeneratorIntegration:
    """Integration tests for description generator."""
    
    def test_end_to_end_description_generation(self):
        """Test end-to-end description generation workflow."""
        # This would be an integration test that requires actual API access
        # For now, we'll create a mock-based integration test
        
        config = AppConfig(
            openai_api_key='test_key',
            model_name='gpt-4',
            max_tokens=2000,
            temperature=0.1
        )
        
        with patch('etl.description_generator_v2.OpenAI') as mock_openai:
            mock_client = Mock()
            mock_openai.return_value = mock_client
            
            # Mock successful API responses
            mock_response = Mock()
            mock_response.choices = [Mock()]
            mock_response.choices[0].message.content = "Generated description."
            mock_client.chat.completions.create.return_value = mock_response
            
            generator = LLMDescriptionGenerator(config)
            
            # Create test data
            table = Table(
                name='test_table',
                columns=[Column('id', 'NUMBER', False)]
            )
            
            # Test the workflow
            description = generator.generate_table_description(table)
            
            assert description == "Generated description."
            mock_client.chat.completions.create.assert_called_once()


# Test fixtures for reuse
@pytest.fixture
def sample_table():
    """Create a sample table for testing."""
    return Table(
        name='sample_table',
        columns=[
            Column('id', 'NUMBER(38,0)', False, 'Primary key'),
            Column('name', 'VARCHAR(100)', False, 'Entity name'),
            Column('email', 'VARCHAR(255)', True, 'Contact email'),
            Column('created_at', 'TIMESTAMP_NTZ', False, 'Creation timestamp')
        ],
        description='Sample table for testing',
        primary_keys=['id'],
        foreign_keys=[]
    )


@pytest.fixture
def sample_schema_with_tables():
    """Create a sample schema with multiple tables."""
    users_table = Table(
        name='users',
        columns=[
            Column('id', 'NUMBER', False),
            Column('email', 'VARCHAR', True)
        ]
    )
    
    orders_table = Table(
        name='orders',
        columns=[
            Column('id', 'NUMBER', False),
            Column('user_id', 'NUMBER', False)
        ]
    )
    
    return SchemaMetadata(
        database='TEST_DB',
        schema='TEST_SCHEMA',
        tables=[users_table, orders_table],
        relationships=[],
        last_updated=datetime.now()
    )