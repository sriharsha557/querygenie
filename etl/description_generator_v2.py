"""
LLM-powered description generation for database schema elements.

This module uses OpenAI/Azure OpenAI to generate human-readable descriptions
for tables and columns based on their names, data types, and sample data.
"""

import logging
import time
from typing import List, Dict, Optional, Any, Tuple
import json
import openai
from openai import OpenAI, AzureOpenAI

from services.models import SchemaMetadata, Table, Column, AppConfig
from services.config import get_app_config
from services.utils import Timer, format_execution_time


class LLMDescriptionGenerator:
    """
    Generates descriptions for database schema elements using LLM.
    """
    
    def __init__(self, config: Optional[AppConfig] = None):
        """
        Initialize description generator.
        
        Args:
            config: Optional application configuration. If None, uses default.
        """
        self.config = config or get_app_config()
        self.logger = logging.getLogger(__name__)
        self.is_groq = False  # Will be set in _initialize_client
        self._client = self._initialize_client()
        
        # Rate limiting
        self._last_request_time = 0
        self._min_request_interval = 0.1  # Minimum seconds between requests
    
    def _initialize_client(self):
        """
        Initialize AI client based on configuration.
        
        Returns:
            Configured AI client.
        """
        try:
            if self.config.openai_api_base == 'groq':
                # Use Groq
                from groq import Groq
                client = Groq(api_key=self.config.openai_api_key)
                self.logger.info("Initialized Groq client")
                self.is_groq = True
            elif self.config.openai_api_base and self.config.openai_api_base != 'groq':
                # Azure OpenAI
                client = AzureOpenAI(
                    api_key=self.config.openai_api_key,
                    api_version=self.config.openai_api_version,
                    azure_endpoint=self.config.openai_api_base
                )
                self.logger.info("Initialized Azure OpenAI client")
                self.is_groq = False
            else:
                # Standard OpenAI
                client = OpenAI(api_key=self.config.openai_api_key)
                self.logger.info("Initialized OpenAI client")
                self.is_groq = False
            
            return client
        except Exception as e:
            self.logger.error(f"Failed to initialize AI client: {str(e)}")
            raise
    
    def _rate_limit(self) -> None:
        """Apply rate limiting between API requests."""
        current_time = time.time()
        time_since_last = current_time - self._last_request_time
        
        if time_since_last < self._min_request_interval:
            sleep_time = self._min_request_interval - time_since_last
            time.sleep(sleep_time)
        
        self._last_request_time = time.time()
    
    def generate_table_description(self, table: Table, 
                                 sample_data: Optional[List[Dict[str, Any]]] = None,
                                 max_retries: int = 3) -> str:
        """
        Generate description for a database table.
        
        Args:
            table: Table object to generate description for.
            sample_data: Optional sample data from the table.
            max_retries: Maximum number of retry attempts.
            
        Returns:
            Generated description for the table.
        """
        self.logger.debug(f"Generating description for table: {table.name}")
        
        # Build context for the LLM
        context = self._build_table_context(table, sample_data)
        
        prompt = f"""
You are a database documentation expert. Generate a clear, concise description for this database table.

Table Information:
{context}

Requirements:
- Write 1-2 sentences describing what this table stores
- Focus on the business purpose and main entities
- Use clear, non-technical language
- Do not include implementation details
- Be specific about what kind of data is stored

Description:"""

        return self._call_llm_with_retry(prompt, max_retries)
    
    def generate_column_description(self, table_name: str, column: Column,
                                  related_columns: Optional[List[Column]] = None,
                                  sample_values: Optional[List[Any]] = None,
                                  max_retries: int = 3) -> str:
        """
        Generate description for a database column.
        
        Args:
            table_name: Name of the table containing the column.
            column: Column object to generate description for.
            related_columns: Optional list of related columns for context.
            sample_values: Optional sample values from the column.
            max_retries: Maximum number of retry attempts.
            
        Returns:
            Generated description for the column.
        """
        self.logger.debug(f"Generating description for column: {table_name}.{column.name}")
        
        # Build context for the LLM
        context = self._build_column_context(table_name, column, related_columns, sample_values)
        
        prompt = f"""
You are a database documentation expert. Generate a clear, concise description for this database column.

Column Information:
{context}

Requirements:
- Write 1 sentence describing what this column stores
- Focus on the business meaning and purpose
- Use clear, non-technical language
- Be specific about the type of data
- Do not repeat the column name unnecessarily

Description:"""

        return self._call_llm_with_retry(prompt, max_retries)
    
    def generate_batch_descriptions(self, tables: List[Table], 
                                  sample_data_map: Optional[Dict[str, List[Dict[str, Any]]]] = None,
                                  batch_size: int = 5) -> Dict[str, Dict[str, str]]:
        """
        Generate descriptions for multiple tables and their columns in batches.
        
        Args:
            tables: List of tables to generate descriptions for.
            sample_data_map: Optional mapping of table names to sample data.
            batch_size: Number of tables to process in each batch.
            
        Returns:
            Dictionary mapping table names to description dictionaries.
        """
        self.logger.info(f"Generating descriptions for {len(tables)} tables in batches of {batch_size}")
        
        results = {}
        
        with Timer() as timer:
            for i in range(0, len(tables), batch_size):
                batch = tables[i:i + batch_size]
                self.logger.info(f"Processing batch {i//batch_size + 1}/{(len(tables) + batch_size - 1)//batch_size}")
                
                for table in batch:
                    try:
                        sample_data = sample_data_map.get(table.name) if sample_data_map else None
                        
                        # Generate table description
                        table_desc = self.generate_table_description(table, sample_data)
                        
                        # Generate column descriptions
                        column_descriptions = {}
                        for column in table.columns:
                            # Extract sample values for this column if available
                            sample_values = None
                            if sample_data:
                                sample_values = [row.get(column.name) for row in sample_data 
                                               if row.get(column.name) is not None][:5]
                            
                            col_desc = self.generate_column_description(
                                table.name, column, table.columns, sample_values
                            )
                            column_descriptions[column.name] = col_desc
                        
                        results[table.name] = {
                            'table_description': table_desc,
                            'column_descriptions': column_descriptions
                        }
                        
                        self.logger.debug(f"Generated descriptions for table {table.name}")
                        
                    except Exception as e:
                        self.logger.error(f"Failed to generate descriptions for table {table.name}: {str(e)}")
                        results[table.name] = {
                            'table_description': f"Table storing {table.name.replace('_', ' ').lower()} data",
                            'column_descriptions': {col.name: f"{col.name.replace('_', ' ').title()}" 
                                                  for col in table.columns}
                        }
                
                # Small delay between batches to avoid rate limiting
                if i + batch_size < len(tables):
                    time.sleep(1)
        
        execution_time = timer.elapsed_seconds
        self.logger.info(f"Batch description generation completed in {format_execution_time(execution_time)}")
        
        return results
    
    def _build_table_context(self, table: Table, 
                           sample_data: Optional[List[Dict[str, Any]]] = None) -> str:
        """
        Build context string for table description generation.
        
        Args:
            table: Table object.
            sample_data: Optional sample data.
            
        Returns:
            Formatted context string.
        """
        context_parts = [
            f"Table Name: {table.name}",
            f"Number of Columns: {len(table.columns)}"
        ]
        
        # Add existing description if available
        if table.description:
            context_parts.append(f"Existing Description: {table.description}")
        
        # Add column information
        column_info = []
        for col in table.columns[:10]:  # Limit to first 10 columns
            col_info = f"- {col.name} ({col.data_type})"
            if not col.nullable:
                col_info += " [NOT NULL]"
            if col.description:
                col_info += f" - {col.description}"
            column_info.append(col_info)
        
        if column_info:
            context_parts.append("Columns:")
            context_parts.extend(column_info)
        
        # Add primary keys
        if table.primary_keys:
            context_parts.append(f"Primary Keys: {', '.join(table.primary_keys)}")
        
        # Add foreign keys
        if table.foreign_keys:
            fk_info = [f"{fk.column} -> {fk.referenced_table}.{fk.referenced_column}" 
                      for fk in table.foreign_keys]
            context_parts.append(f"Foreign Keys: {', '.join(fk_info)}")
        
        # Add sample data if available
        if sample_data:
            context_parts.append("Sample Data:")
            for i, row in enumerate(sample_data[:3]):  # Limit to 3 sample rows
                row_str = ", ".join([f"{k}: {v}" for k, v in list(row.items())[:5]])  # Limit columns
                context_parts.append(f"  Row {i+1}: {row_str}")
        
        return "\n".join(context_parts)
    
    def _build_column_context(self, table_name: str, column: Column,
                            related_columns: Optional[List[Column]] = None,
                            sample_values: Optional[List[Any]] = None) -> str:
        """
        Build context string for column description generation.
        
        Args:
            table_name: Name of the table.
            column: Column object.
            related_columns: Optional related columns.
            sample_values: Optional sample values.
            
        Returns:
            Formatted context string.
        """
        context_parts = [
            f"Table: {table_name}",
            f"Column Name: {column.name}",
            f"Data Type: {column.data_type}",
            f"Nullable: {'Yes' if column.nullable else 'No'}"
        ]
        
        # Add existing description if available
        if column.description:
            context_parts.append(f"Existing Description: {column.description}")
        
        # Add sample values if available
        if sample_values:
            # Clean and format sample values
            clean_values = [str(v) for v in sample_values if v is not None][:5]
            if clean_values:
                context_parts.append(f"Sample Values: {', '.join(clean_values)}")
        
        # Add related column context
        if related_columns:
            related_names = [col.name for col in related_columns if col.name != column.name][:5]
            if related_names:
                context_parts.append(f"Related Columns: {', '.join(related_names)}")
        
        return "\n".join(context_parts)
    
    def _call_llm_with_retry(self, prompt: str, max_retries: int = 3) -> str:
        """
        Call LLM API with retry logic.
        
        Args:
            prompt: Prompt to send to LLM.
            max_retries: Maximum number of retry attempts.
            
        Returns:
            Generated description.
        """
        last_error = None
        
        for attempt in range(max_retries + 1):
            try:
                self._rate_limit()
                
                response = self._client.chat.completions.create(
                    model=self.config.model_name,
                    messages=[
                        {"role": "system", "content": "You are a helpful database documentation expert."},
                        {"role": "user", "content": prompt}
                    ],
                    max_tokens=self.config.max_tokens // 4,  # Use smaller token limit for descriptions
                    temperature=self.config.temperature
                )
                
                description = response.choices[0].message.content.strip()
                
                # Clean up the description
                description = self._clean_description(description)
                
                return description
                
            except Exception as e:
                last_error = str(e)
                self.logger.warning(f"LLM API call attempt {attempt + 1} failed: {last_error}")
                
                if attempt < max_retries:
                    # Exponential backoff
                    wait_time = (2 ** attempt) * 1.0
                    time.sleep(wait_time)
                else:
                    break
        
        # All retries failed, return a fallback description
        self.logger.error(f"All LLM API attempts failed. Last error: {last_error}")
        return "Description not available"
    
    def _clean_description(self, description: str) -> str:
        """
        Clean and format the generated description.
        
        Args:
            description: Raw description from LLM.
            
        Returns:
            Cleaned description.
        """
        # Remove common prefixes
        prefixes_to_remove = [
            "Description:", "This table", "This column", "The table", "The column"
        ]
        
        cleaned = description.strip()
        
        for prefix in prefixes_to_remove:
            if cleaned.startswith(prefix):
                cleaned = cleaned[len(prefix):].strip()
                if cleaned.startswith(":"):
                    cleaned = cleaned[1:].strip()
        
        # Ensure first letter is capitalized
        if cleaned and not cleaned[0].isupper():
            cleaned = cleaned[0].upper() + cleaned[1:]
        
        # Ensure it ends with a period
        if cleaned and not cleaned.endswith('.'):
            cleaned += '.'
        
        return cleaned
    
    def apply_descriptions_to_schema(self, schema: SchemaMetadata,
                                   descriptions: Dict[str, Dict[str, str]]) -> SchemaMetadata:
        """
        Apply generated descriptions to schema metadata.
        
        Args:
            schema: Original schema metadata.
            descriptions: Generated descriptions mapping.
            
        Returns:
            Schema metadata with applied descriptions.
        """
        self.logger.info("Applying generated descriptions to schema metadata")
        
        # Create new tables with descriptions
        updated_tables = []
        
        for table in schema.tables:
            if table.name in descriptions:
                table_descriptions = descriptions[table.name]
                
                # Update table description
                updated_table = Table(
                    name=table.name,
                    columns=[],  # Will be populated below
                    description=table_descriptions.get('table_description', table.description),
                    primary_keys=table.primary_keys,
                    foreign_keys=table.foreign_keys
                )
                
                # Update column descriptions
                updated_columns = []
                column_descriptions = table_descriptions.get('column_descriptions', {})
                
                for column in table.columns:
                    updated_column = Column(
                        name=column.name,
                        data_type=column.data_type,
                        nullable=column.nullable,
                        description=column_descriptions.get(column.name, column.description)
                    )
                    updated_columns.append(updated_column)
                
                updated_table.columns = updated_columns
                updated_tables.append(updated_table)
            else:
                # Keep original table if no descriptions generated
                updated_tables.append(table)
        
        # Create new schema metadata with updated tables
        updated_schema = SchemaMetadata(
            database=schema.database,
            schema=schema.schema,
            tables=updated_tables,
            relationships=schema.relationships,
            last_updated=schema.last_updated
        )
        
        self.logger.info("Successfully applied descriptions to schema metadata")
        return updated_schema


# Global description generator instance
description_generator = LLMDescriptionGenerator()


def generate_schema_descriptions(schema: SchemaMetadata,
                               sample_data_map: Optional[Dict[str, List[Dict[str, Any]]]] = None) -> SchemaMetadata:
    """
    Generate descriptions for all tables and columns in a schema.
    
    Args:
        schema: Schema metadata to enhance.
        sample_data_map: Optional sample data for tables.
        
    Returns:
        Schema metadata with generated descriptions.
    """
    descriptions = description_generator.generate_batch_descriptions(schema.tables, sample_data_map)
    return description_generator.apply_descriptions_to_schema(schema, descriptions)


def generate_table_description_only(table: Table, 
                                  sample_data: Optional[List[Dict[str, Any]]] = None) -> str:
    """
    Generate description for a single table.
    
    Args:
        table: Table to generate description for.
        sample_data: Optional sample data.
        
    Returns:
        Generated table description.
    """
    return description_generator.generate_table_description(table, sample_data)