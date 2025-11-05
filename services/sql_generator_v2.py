"""
Core NL2SQL translation logic for QueryGenie.

This module implements the natural language to SQL translation engine
using LLM integration with schema context injection and validation.
"""

import logging
import re
from typing import List, Dict, Optional, Any, Tuple
import openai
from openai import OpenAI, AzureOpenAI

from services.models import (
    SchemaContext, SQLResult, ValidationResult, AppConfig,
    Table, Column, Relationship
)
from services.interfaces import NL2SQLEngineInterface
from services.config import get_app_config
from services.utils import Timer, format_execution_time, sanitize_sql


class SQLValidator:
    """Validates generated SQL queries for syntax and structure."""
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        
        # Common SQL keywords and patterns
        self.sql_keywords = {
            'SELECT', 'FROM', 'WHERE', 'JOIN', 'INNER', 'LEFT', 'RIGHT', 'FULL',
            'GROUP', 'BY', 'HAVING', 'ORDER', 'LIMIT', 'UNION', 'INTERSECT',
            'EXCEPT', 'WITH', 'AS', 'AND', 'OR', 'NOT', 'IN', 'EXISTS',
            'CASE', 'WHEN', 'THEN', 'ELSE', 'END', 'DISTINCT', 'ALL'
        }
        
        # Snowflake-specific functions
        self.snowflake_functions = {
            'DATE_TRUNC', 'DATEADD', 'DATEDIFF', 'CURRENT_TIMESTAMP',
            'QUALIFY', 'ROW_NUMBER', 'RANK', 'DENSE_RANK', 'LAG', 'LEAD',
            'ILIKE', 'RLIKE', 'PARSE_JSON', 'FLATTEN', 'COALESCE', 'NVL'
        }
    
    def validate_sql_syntax(self, sql: str) -> ValidationResult:
        """
        Validate SQL syntax and structure.
        
        Args:
            sql: SQL query to validate.
            
        Returns:
            ValidationResult with errors and warnings.
        """
        errors = []
        warnings = []
        
        try:
            # Basic syntax checks
            sql_upper = sql.upper().strip()
            
            # Check if it starts with SELECT
            if not sql_upper.startswith('SELECT'):
                errors.append("Query must start with SELECT statement")
            
            # Check for balanced parentheses
            if sql.count('(') != sql.count(')'):
                errors.append("Unbalanced parentheses in query")
            
            # Check for balanced quotes
            single_quotes = sql.count("'") - sql.count("\\'")
            if single_quotes % 2 != 0:
                errors.append("Unbalanced single quotes in query")
            
            # Check for basic SQL structure
            if 'SELECT' in sql_upper and 'FROM' not in sql_upper:
                warnings.append("Query may be missing FROM clause")
            
            # Check for potential SQL injection patterns
            dangerous_patterns = ['DROP', 'DELETE', 'INSERT', 'UPDATE', 'TRUNCATE', 'ALTER']
            for pattern in dangerous_patterns:
                if pattern in sql_upper:
                    errors.append(f"Potentially dangerous SQL operation detected: {pattern}")
            
            # Check for semicolon at end (should not be there for single queries)
            if sql.strip().endswith(';'):
                warnings.append("Remove semicolon at end of query")
            
            # Validate common syntax patterns
            self._validate_common_patterns(sql, errors, warnings)
            
        except Exception as e:
            errors.append(f"Validation error: {str(e)}")
        
        is_valid = len(errors) == 0
        return ValidationResult(is_valid=is_valid, errors=errors, warnings=warnings)
    
    def _validate_common_patterns(self, sql: str, errors: List[str], warnings: List[str]) -> None:
        """
        Validate common SQL patterns and structures.
        
        Args:
            sql: SQL query to validate.
            errors: List to append errors to.
            warnings: List to append warnings to.
        """
        sql_upper = sql.upper()
        
        # Check GROUP BY usage
        if 'GROUP BY' in sql_upper:
            # Should have aggregate functions
            aggregate_functions = ['COUNT', 'SUM', 'AVG', 'MIN', 'MAX']
            has_aggregate = any(func in sql_upper for func in aggregate_functions)
            if not has_aggregate:
                warnings.append("GROUP BY clause without aggregate functions")
        
        # Check HAVING without GROUP BY
        if 'HAVING' in sql_upper and 'GROUP BY' not in sql_upper:
            errors.append("HAVING clause requires GROUP BY")
        
        # Check for potential column ambiguity in joins
        if 'JOIN' in sql_upper:
            # Look for unqualified column references that might be ambiguous
            # This is a simplified check
            if sql.count('.') < sql_upper.count('JOIN'):
                warnings.append("Consider qualifying column names in JOIN queries")
    
    def validate_against_schema(self, sql: str, schema_context: SchemaContext) -> ValidationResult:
        """
        Validate SQL query against provided schema context.
        
        Args:
            sql: SQL query to validate.
            schema_context: Schema context with available tables and columns.
            
        Returns:
            ValidationResult with schema-specific errors and warnings.
        """
        errors = []
        warnings = []
        
        try:
            # Extract table and column references from SQL
            referenced_tables = self._extract_table_references(sql)
            referenced_columns = self._extract_column_references(sql)
            
            # Get available tables and columns from schema
            available_tables = {table.name.upper(): table for table in schema_context.relevant_tables}
            
            # Validate table references
            for table_ref in referenced_tables:
                table_name = table_ref.upper()
                if table_name not in available_tables:
                    errors.append(f"Table '{table_ref}' not found in schema")
            
            # Validate column references
            for table_name, columns in referenced_columns.items():
                table_name_upper = table_name.upper() if table_name else None
                
                if table_name_upper and table_name_upper in available_tables:
                    available_cols = {col.name.upper(): col for col in available_tables[table_name_upper].columns}
                    
                    for col_name in columns:
                        col_name_upper = col_name.upper()
                        if col_name_upper not in available_cols:
                            errors.append(f"Column '{col_name}' not found in table '{table_name}'")
                elif not table_name_upper:
                    # Unqualified column - check if it exists in any available table
                    found = False
                    for table in available_tables.values():
                        if any(col.name.upper() == col_name.upper() for col in table.columns):
                            found = True
                            break
                    
                    if not found:
                        for col_name in columns:
                            errors.append(f"Column '{col_name}' not found in any available table")
            
        except Exception as e:
            warnings.append(f"Schema validation error: {str(e)}")
        
        is_valid = len(errors) == 0
        return ValidationResult(is_valid=is_valid, errors=errors, warnings=warnings)
    
    def _extract_table_references(self, sql: str) -> List[str]:
        """Extract table references from SQL query."""
        # Simplified table extraction - looks for FROM and JOIN clauses
        table_pattern = r'(?:FROM|JOIN)\s+([a-zA-Z_][a-zA-Z0-9_]*(?:\.[a-zA-Z_][a-zA-Z0-9_]*)?)'
        matches = re.findall(table_pattern, sql, re.IGNORECASE)
        
        # Extract just the table name (remove schema prefix if present)
        tables = []
        for match in matches:
            if '.' in match:
                tables.append(match.split('.')[-1])
            else:
                tables.append(match)
        
        return list(set(tables))  # Remove duplicates
    
    def _extract_column_references(self, sql: str) -> Dict[str, List[str]]:
        """Extract column references from SQL query."""
        # This is a simplified extraction - a full parser would be more accurate
        column_refs = {}
        
        # Look for qualified column references (table.column)
        qualified_pattern = r'([a-zA-Z_][a-zA-Z0-9_]*)\.([a-zA-Z_][a-zA-Z0-9_]*)'
        qualified_matches = re.findall(qualified_pattern, sql, re.IGNORECASE)
        
        for table, column in qualified_matches:
            if table not in column_refs:
                column_refs[table] = []
            column_refs[table].append(column)
        
        # Look for unqualified column references (simplified)
        # This would need more sophisticated parsing in production
        
        return column_refs


class NL2SQLEngine(NL2SQLEngineInterface):
    """
    Core natural language to SQL translation engine.
    """
    
    def __init__(self, config: Optional[AppConfig] = None):
        """
        Initialize NL2SQL engine.
        
        Args:
            config: Optional application configuration.
        """
        self.config = config or get_app_config()
        self.logger = logging.getLogger(__name__)
        self.validator = SQLValidator()
        self.is_groq = False  # Will be set in _initialize_client
        self._client = self._initialize_client()
        
        # Load system prompt
        self.system_prompt = self._load_system_prompt()
        
        # Query cache for similar queries
        self._query_cache: Dict[str, SQLResult] = {}
        self._max_cache_size = 100
    
    def _initialize_client(self):
        """Initialize AI client (OpenAI or Groq)."""
        try:
            if self.config.openai_api_base == 'groq':
                # Use Groq
                from groq import Groq
                client = Groq(api_key=self.config.openai_api_key)
                self.logger.info("Initialized Groq client for NL2SQL")
                self.is_groq = True
            elif self.config.openai_api_base and self.config.openai_api_base != 'groq':
                # Azure OpenAI
                client = AzureOpenAI(
                    api_key=self.config.openai_api_key,
                    api_version=self.config.openai_api_version,
                    azure_endpoint=self.config.openai_api_base
                )
                self.logger.info("Initialized Azure OpenAI client for NL2SQL")
                self.is_groq = False
            else:
                # Standard OpenAI
                client = OpenAI(api_key=self.config.openai_api_key)
                self.logger.info("Initialized OpenAI client for NL2SQL")
                self.is_groq = False
            
            return client
        except Exception as e:
            self.logger.error(f"Failed to initialize AI client: {str(e)}")
            raise
    
    def _load_system_prompt(self) -> str:
        """Load system prompt from file."""
        try:
            with open('etl/sql_system_prompt.txt', 'r') as f:
                return f.read().strip()
        except FileNotFoundError:
            self.logger.warning("System prompt file not found, using default")
            return "You are an expert SQL query generator for Snowflake databases."
    
    def translate_query(self, nl_query: str, schema_context: SchemaContext) -> SQLResult:
        """
        Translate natural language query to SQL.
        
        Args:
            nl_query: Natural language query.
            schema_context: Relevant schema context.
            
        Returns:
            Generated SQL with validation results.
        """
        with Timer() as timer:
            self.logger.info(f"Translating query: {nl_query[:100]}...")
            
            try:
                # Check cache first
                cache_key = self._generate_cache_key(nl_query, schema_context)
                if cache_key in self._query_cache:
                    self.logger.info("Cache hit for NL2SQL translation")
                    return self._query_cache[cache_key]
                
                # Build context for LLM
                context_prompt = self._build_schema_context_prompt(schema_context)
                
                # Generate SQL using LLM
                sql = self._generate_sql_with_llm(nl_query, context_prompt)
                
                # Validate generated SQL
                syntax_validation = self.validate_sql(sql)
                schema_validation = self.validator.validate_against_schema(sql, schema_context)
                
                # Combine validation results
                combined_validation = ValidationResult(
                    is_valid=syntax_validation.is_valid and schema_validation.is_valid,
                    errors=syntax_validation.errors + schema_validation.errors,
                    warnings=syntax_validation.warnings + schema_validation.warnings
                )
                
                # Generate explanation
                explanation = self.explain_translation(nl_query, sql)
                
                # Calculate confidence score
                confidence_score = self._calculate_confidence_score(
                    nl_query, sql, combined_validation, schema_context
                )
                
                result = SQLResult(
                    sql=sql,
                    validation=combined_validation,
                    explanation=explanation,
                    confidence_score=confidence_score
                )
                
                # Cache the result
                self._cache_result(cache_key, result)
                
                execution_time = timer.elapsed_seconds
                self.logger.info(
                    f"NL2SQL translation completed in {format_execution_time(execution_time)}. "
                    f"Valid: {combined_validation.is_valid}, Confidence: {confidence_score:.2f}"
                )
                
                return result
                
            except Exception as e:
                error_msg = f"NL2SQL translation failed: {str(e)}"
                self.logger.error(error_msg)
                
                return SQLResult(
                    sql="",
                    validation=ValidationResult(is_valid=False, errors=[error_msg]),
                    explanation="Translation failed due to an error",
                    confidence_score=0.0
                )
    
    def _generate_sql_with_llm(self, nl_query: str, context_prompt: str) -> str:
        """
        Generate SQL using LLM with context.
        
        Args:
            nl_query: Natural language query.
            context_prompt: Schema context prompt.
            
        Returns:
            Generated SQL query.
        """
        # Build the complete prompt
        user_prompt = f"""
Schema Context:
{context_prompt}

Natural Language Query: {nl_query}

Generate a Snowflake SQL query that answers this question using only the tables and columns provided in the schema context above.
"""

        try:
            response = self._client.chat.completions.create(
                model=self.config.model_name,
                messages=[
                    {"role": "system", "content": self.system_prompt},
                    {"role": "user", "content": user_prompt}
                ],
                max_tokens=self.config.max_tokens,
                temperature=self.config.temperature
            )
            
            sql = response.choices[0].message.content.strip()
            
            # Clean up the SQL
            sql = self._clean_generated_sql(sql)
            
            return sql
            
        except Exception as e:
            self.logger.error(f"LLM SQL generation failed: {str(e)}")
            raise
    
    def _build_schema_context_prompt(self, schema_context: SchemaContext) -> str:
        """
        Build schema context prompt for LLM.
        
        Args:
            schema_context: Schema context with tables and relationships.
            
        Returns:
            Formatted schema context prompt.
        """
        context_parts = []
        
        # Add table information
        context_parts.append("Available Tables:")
        for table in schema_context.relevant_tables:
            table_info = [f"\nTable: {table.name}"]
            
            if table.description:
                table_info.append(f"Description: {table.description}")
            
            table_info.append("Columns:")
            for column in table.columns:
                col_info = f"  - {column.name} ({column.data_type})"
                if not column.nullable:
                    col_info += " NOT NULL"
                if column.description:
                    col_info += f" - {column.description}"
                table_info.append(col_info)
            
            if table.primary_keys:
                table_info.append(f"Primary Keys: {', '.join(table.primary_keys)}")
            
            if table.foreign_keys:
                fk_info = [f"{fk.column} -> {fk.referenced_table}.{fk.referenced_column}" 
                          for fk in table.foreign_keys]
                table_info.append(f"Foreign Keys: {', '.join(fk_info)}")
            
            context_parts.extend(table_info)
        
        # Add relationship information
        if schema_context.relationships:
            context_parts.append("\nTable Relationships:")
            for rel in schema_context.relationships:
                rel_info = f"  {rel.from_table}.{rel.from_column} -> {rel.to_table}.{rel.to_column} ({rel.relationship_type})"
                context_parts.append(rel_info)
        
        return "\n".join(context_parts)
    
    def _clean_generated_sql(self, sql: str) -> str:
        """
        Clean and format generated SQL.
        
        Args:
            sql: Raw SQL from LLM.
            
        Returns:
            Cleaned SQL query.
        """
        # Remove markdown code blocks if present
        if sql.startswith('```'):
            lines = sql.split('\n')
            # Remove first and last lines if they're markdown
            if lines[0].startswith('```'):
                lines = lines[1:]
            if lines and lines[-1].startswith('```'):
                lines = lines[:-1]
            sql = '\n'.join(lines)
        
        # Remove extra whitespace
        sql = sql.strip()
        
        # Remove trailing semicolon
        if sql.endswith(';'):
            sql = sql[:-1]
        
        # Basic sanitization
        sql = sanitize_sql(sql)
        
        return sql
    
    def validate_sql(self, sql: str) -> ValidationResult:
        """
        Validate SQL syntax and structure.
        
        Args:
            sql: SQL query to validate.
            
        Returns:
            Validation results.
        """
        return self.validator.validate_sql_syntax(sql)
    
    def optimize_query(self, sql: str) -> str:
        """
        Optimize SQL query for performance.
        
        Args:
            sql: Original SQL query.
            
        Returns:
            Optimized SQL query.
        """
        # Basic optimization suggestions
        optimized_sql = sql
        
        # Add LIMIT if not present and query might return large results
        if 'LIMIT' not in sql.upper() and 'COUNT(' not in sql.upper():
            if any(keyword in sql.upper() for keyword in ['SELECT *', 'JOIN']):
                self.logger.info("Adding LIMIT clause for performance")
                optimized_sql += " LIMIT 1000"
        
        # Suggest using QUALIFY instead of subqueries for window functions
        # This would require more sophisticated SQL parsing
        
        return optimized_sql
    
    def explain_translation(self, nl_query: str, sql: str) -> str:
        """
        Explain how natural language was translated to SQL.
        
        Args:
            nl_query: Original natural language query.
            sql: Generated SQL query.
            
        Returns:
            Human-readable explanation.
        """
        try:
            explanation_prompt = f"""
Explain how this natural language question was translated into SQL:

Question: {nl_query}
SQL: {sql}

Provide a brief, clear explanation of:
1. What data the query retrieves
2. Which tables and columns are used
3. Any joins, filters, or aggregations applied
4. The overall logic of the query

Keep the explanation concise and user-friendly.
"""

            response = self._client.chat.completions.create(
                model=self.config.model_name,
                messages=[
                    {"role": "system", "content": "You are a helpful SQL expert who explains queries clearly."},
                    {"role": "user", "content": explanation_prompt}
                ],
                max_tokens=self.config.max_tokens // 2,
                temperature=0.3
            )
            
            return response.choices[0].message.content.strip()
            
        except Exception as e:
            self.logger.warning(f"Failed to generate explanation: {str(e)}")
            return "Explanation not available"
    
    def _calculate_confidence_score(self, nl_query: str, sql: str, 
                                  validation: ValidationResult, 
                                  schema_context: SchemaContext) -> float:
        """
        Calculate confidence score for the generated SQL.
        
        Args:
            nl_query: Original natural language query.
            sql: Generated SQL query.
            validation: Validation results.
            schema_context: Schema context used.
            
        Returns:
            Confidence score between 0.0 and 1.0.
        """
        score = 1.0
        
        # Reduce score for validation errors
        if not validation.is_valid:
            score -= 0.5
        
        # Reduce score for warnings
        score -= len(validation.warnings) * 0.1
        
        # Reduce score if query is very simple or very complex
        sql_complexity = len(sql.split())
        if sql_complexity < 5:
            score -= 0.2  # Too simple, might be incomplete
        elif sql_complexity > 100:
            score -= 0.1  # Very complex, higher chance of errors
        
        # Increase score if query uses schema elements appropriately
        table_names = [table.name.lower() for table in schema_context.relevant_tables]
        sql_lower = sql.lower()
        
        tables_used = sum(1 for table in table_names if table in sql_lower)
        if tables_used > 0:
            score += 0.1 * min(tables_used, 3) / 3  # Bonus for using relevant tables
        
        # Ensure score is between 0 and 1
        return max(0.0, min(1.0, score))
    
    def _generate_cache_key(self, nl_query: str, schema_context: SchemaContext) -> str:
        """Generate cache key for query and context."""
        import hashlib
        
        # Create a hash of the query and relevant schema elements
        context_str = f"{nl_query}|{len(schema_context.relevant_tables)}"
        for table in schema_context.relevant_tables:
            context_str += f"|{table.name}|{len(table.columns)}"
        
        return hashlib.md5(context_str.encode()).hexdigest()
    
    def _cache_result(self, cache_key: str, result: SQLResult) -> None:
        """Cache translation result."""
        if len(self._query_cache) >= self._max_cache_size:
            # Remove oldest entry (simple FIFO)
            oldest_key = next(iter(self._query_cache))
            del self._query_cache[oldest_key]
        
        self._query_cache[cache_key] = result
    
    def clear_cache(self) -> None:
        """Clear the query cache."""
        self._query_cache.clear()
        self.logger.info("NL2SQL query cache cleared")
    
    def get_cache_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        return {
            'cache_size': len(self._query_cache),
            'max_cache_size': self._max_cache_size,
            'cache_hit_rate': getattr(self, '_cache_hits', 0) / max(getattr(self, '_total_queries', 1), 1)
        }


# Global NL2SQL engine instance
nl2sql_engine = NL2SQLEngine()


def translate_natural_language_to_sql(nl_query: str, schema_context: SchemaContext) -> SQLResult:
    """
    Translate natural language query to SQL using global engine.
    
    Args:
        nl_query: Natural language query.
        schema_context: Schema context.
        
    Returns:
        SQL translation result.
    """
    return nl2sql_engine.translate_query(nl_query, schema_context)


def validate_sql_query(sql: str) -> ValidationResult:
    """
    Validate SQL query using global engine.
    
    Args:
        sql: SQL query to validate.
        
    Returns:
        Validation results.
    """
    return nl2sql_engine.validate_sql(sql)