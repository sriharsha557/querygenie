"""
Query optimization and performance enhancement for Snowflake SQL.

This module provides query optimization techniques specific to Snowflake
including performance analysis, caching, and optimization suggestions.
"""

import logging
import re
from typing import List, Dict, Optional, Any, Tuple
from dataclasses import dataclass
from enum import Enum

from services.models import SchemaContext, QueryResult


class OptimizationLevel(Enum):
    """Optimization levels for query enhancement."""
    BASIC = "basic"
    MODERATE = "moderate"
    AGGRESSIVE = "aggressive"


@dataclass
class OptimizationSuggestion:
    """Represents a query optimization suggestion."""
    type: str
    description: str
    impact: str  # 'low', 'medium', 'high'
    original_sql: str
    optimized_sql: str
    explanation: str


@dataclass
class PerformanceMetrics:
    """Performance metrics for query analysis."""
    estimated_complexity: str  # 'low', 'medium', 'high'
    table_scan_count: int
    join_count: int
    subquery_count: int
    aggregate_count: int
    has_limit: bool
    has_order_by: bool
    potential_issues: List[str]


class SnowflakeQueryOptimizer:
    """
    Snowflake-specific query optimizer with performance enhancements.
    """
    
    def __init__(self):
        self.logger = logging.getLogger(__name__)
        
        # Snowflake-specific optimization patterns
        self.optimization_patterns = {
            'qualify_over_subquery': {
                'pattern': r'SELECT.*FROM\s*\(\s*SELECT.*ROW_NUMBER\(\).*\)\s*WHERE.*=\s*1',
                'replacement': 'QUALIFY ROW_NUMBER() OVER (...) = 1'
            },
            'date_trunc_optimization': {
                'pattern': r'DATE_PART\([\'"]YEAR[\'"],\s*([^)]+)\)',
                'replacement': r'DATE_TRUNC(\'YEAR\', \1)'
            }
        }
    
    def optimize_query(self, sql: str, schema_context: Optional[SchemaContext] = None,
                      optimization_level: OptimizationLevel = OptimizationLevel.MODERATE) -> str:
        """
        Optimize SQL query for Snowflake performance.
        
        Args:
            sql: Original SQL query.
            schema_context: Optional schema context for table-specific optimizations.
            optimization_level: Level of optimization to apply.
            
        Returns:
            Optimized SQL query.
        """
        self.logger.info(f"Optimizing query with {optimization_level.value} level")
        
        optimized_sql = sql
        
        # Apply optimizations based on level
        if optimization_level in [OptimizationLevel.BASIC, OptimizationLevel.MODERATE, OptimizationLevel.AGGRESSIVE]:
            optimized_sql = self._apply_basic_optimizations(optimized_sql)
        
        if optimization_level in [OptimizationLevel.MODERATE, OptimizationLevel.AGGRESSIVE]:
            optimized_sql = self._apply_moderate_optimizations(optimized_sql, schema_context)
        
        if optimization_level == OptimizationLevel.AGGRESSIVE:
            optimized_sql = self._apply_aggressive_optimizations(optimized_sql, schema_context)
        
        return optimized_sql
    
    def _apply_basic_optimizations(self, sql: str) -> str:
        """Apply basic query optimizations."""
        optimized = sql
        
        # Add LIMIT if not present for potentially large result sets
        if not re.search(r'\bLIMIT\b', optimized, re.IGNORECASE):
            if re.search(r'SELECT\s+\*', optimized, re.IGNORECASE):
                optimized += " LIMIT 10000"
                self.logger.debug("Added LIMIT clause for SELECT * query")
        
        # Replace ILIKE with LIKE when case sensitivity is not needed
        # (This is a simplified check - would need more context in practice)
        
        # Optimize date comparisons
        optimized = re.sub(
            r'DATE_PART\([\'"](\w+)[\'"],\s*([^)]+)\)',
            r'DATE_TRUNC(\'\1\', \2)',
            optimized,
            flags=re.IGNORECASE
        )
        
        return optimized
    
    def _apply_moderate_optimizations(self, sql: str, schema_context: Optional[SchemaContext]) -> str:
        """Apply moderate query optimizations."""
        optimized = sql
        
        # Use QUALIFY instead of subqueries for window functions
        optimized = self._optimize_window_functions(optimized)
        
        # Optimize JOIN order (simplified heuristic)
        if schema_context:
            optimized = self._optimize_join_order(optimized, schema_context)
        
        # Add column pruning suggestions
        optimized = self._optimize_column_selection(optimized)
        
        return optimized
    
    def _apply_aggressive_optimizations(self, sql: str, schema_context: Optional[SchemaContext]) -> str:
        """Apply aggressive query optimizations."""
        optimized = sql
        
        # Add clustering key hints if available
        if schema_context:
            optimized = self._add_clustering_hints(optimized, schema_context)
        
        # Suggest partitioning for large scans
        optimized = self._optimize_for_partitioning(optimized)
        
        return optimized
    
    def _optimize_window_functions(self, sql: str) -> str:
        """Optimize window functions using QUALIFY."""
        # Pattern to match subqueries with ROW_NUMBER() = 1
        pattern = r'SELECT\s+\*\s+FROM\s*\(\s*(SELECT.*?ROW_NUMBER\(\).*?)\s*\)\s*(?:AS\s+\w+\s+)?WHERE\s+\w+\s*=\s*1'
        
        def replace_with_qualify(match):
            inner_select = match.group(1)
            # Add QUALIFY clause instead of subquery
            return f"{inner_select} QUALIFY ROW_NUMBER() OVER (...) = 1"
        
        optimized = re.sub(pattern, replace_with_qualify, sql, flags=re.IGNORECASE | re.DOTALL)
        
        if optimized != sql:
            self.logger.debug("Optimized window function with QUALIFY")
        
        return optimized
    
    def _optimize_join_order(self, sql: str, schema_context: SchemaContext) -> str:
        """Optimize JOIN order based on table sizes (heuristic)."""
        # This is a simplified optimization - would need actual table statistics
        # For now, just ensure smaller tables are joined first when possible
        return sql
    
    def _optimize_column_selection(self, sql: str) -> str:
        """Optimize column selection to avoid unnecessary data transfer."""
        # Replace SELECT * with specific columns when possible
        # This would require more sophisticated parsing in practice
        return sql
    
    def _add_clustering_hints(self, sql: str, schema_context: SchemaContext) -> str:
        """Add clustering key hints for better performance."""
        # Add hints based on clustering keys if available
        return sql
    
    def _optimize_for_partitioning(self, sql: str) -> str:
        """Optimize query for partition pruning."""
        # Add date filters and other partition-friendly conditions
        return sql
    
    def analyze_performance(self, sql: str, schema_context: Optional[SchemaContext] = None) -> PerformanceMetrics:
        """
        Analyze query performance characteristics.
        
        Args:
            sql: SQL query to analyze.
            schema_context: Optional schema context.
            
        Returns:
            Performance metrics and analysis.
        """
        sql_upper = sql.upper()
        
        # Count different query elements
        table_scan_count = len(re.findall(r'\bFROM\b|\bJOIN\b', sql_upper))
        join_count = len(re.findall(r'\bJOIN\b', sql_upper))
        subquery_count = sql.count('(') - sql.count(')')  # Simplified
        aggregate_count = len(re.findall(r'\b(COUNT|SUM|AVG|MIN|MAX)\b', sql_upper))
        
        has_limit = 'LIMIT' in sql_upper
        has_order_by = 'ORDER BY' in sql_upper
        
        # Estimate complexity
        complexity_score = (
            table_scan_count * 2 +
            join_count * 3 +
            subquery_count * 2 +
            aggregate_count * 1
        )
        
        if complexity_score < 5:
            estimated_complexity = 'low'
        elif complexity_score < 15:
            estimated_complexity = 'medium'
        else:
            estimated_complexity = 'high'
        
        # Identify potential issues
        potential_issues = []
        
        if 'SELECT *' in sql_upper and not has_limit:
            potential_issues.append("SELECT * without LIMIT may return large result sets")
        
        if join_count > 3:
            potential_issues.append("Multiple JOINs may impact performance")
        
        if has_order_by and not has_limit:
            potential_issues.append("ORDER BY without LIMIT sorts entire result set")
        
        if 'DISTINCT' in sql_upper and aggregate_count > 0:
            potential_issues.append("DISTINCT with aggregates may be inefficient")
        
        return PerformanceMetrics(
            estimated_complexity=estimated_complexity,
            table_scan_count=table_scan_count,
            join_count=join_count,
            subquery_count=max(0, subquery_count),  # Ensure non-negative
            aggregate_count=aggregate_count,
            has_limit=has_limit,
            has_order_by=has_order_by,
            potential_issues=potential_issues
        )
    
    def get_optimization_suggestions(self, sql: str, 
                                   schema_context: Optional[SchemaContext] = None) -> List[OptimizationSuggestion]:
        """
        Get specific optimization suggestions for a query.
        
        Args:
            sql: SQL query to analyze.
            schema_context: Optional schema context.
            
        Returns:
            List of optimization suggestions.
        """
        suggestions = []
        
        # Analyze current query
        metrics = self.analyze_performance(sql, schema_context)
        
        # Generate suggestions based on analysis
        if 'SELECT *' in sql.upper() and not metrics.has_limit:
            suggestions.append(OptimizationSuggestion(
                type="limit_clause",
                description="Add LIMIT clause to prevent large result sets",
                impact="high",
                original_sql=sql,
                optimized_sql=sql + " LIMIT 1000",
                explanation="Adding LIMIT prevents accidentally returning millions of rows"
            ))
        
        if metrics.join_count > 2 and not any('INDEX' in issue for issue in metrics.potential_issues):
            suggestions.append(OptimizationSuggestion(
                type="join_optimization",
                description="Consider optimizing JOIN order",
                impact="medium",
                original_sql=sql,
                optimized_sql=sql,  # Would need actual optimization
                explanation="Joining smaller tables first can improve performance"
            ))
        
        if 'ORDER BY' in sql.upper() and not metrics.has_limit:
            suggestions.append(OptimizationSuggestion(
                type="sort_optimization",
                description="Add LIMIT to ORDER BY queries",
                impact="medium",
                original_sql=sql,
                optimized_sql=sql + " LIMIT 100",
                explanation="ORDER BY without LIMIT sorts the entire result set"
            ))
        
        # Check for window function optimization opportunities
        if re.search(r'ROW_NUMBER\(\)', sql, re.IGNORECASE):
            if 'QUALIFY' not in sql.upper():
                suggestions.append(OptimizationSuggestion(
                    type="qualify_optimization",
                    description="Use QUALIFY instead of subquery for window functions",
                    impact="medium",
                    original_sql=sql,
                    optimized_sql=self._optimize_window_functions(sql),
                    explanation="QUALIFY is more efficient than subqueries for filtering window functions"
                ))
        
        return suggestions
    
    def estimate_query_cost(self, sql: str, schema_context: Optional[SchemaContext] = None) -> Dict[str, Any]:
        """
        Estimate query execution cost (simplified heuristic).
        
        Args:
            sql: SQL query to analyze.
            schema_context: Optional schema context.
            
        Returns:
            Cost estimation metrics.
        """
        metrics = self.analyze_performance(sql, schema_context)
        
        # Simple cost model based on query characteristics
        base_cost = 1.0
        
        # Factor in different operations
        scan_cost = metrics.table_scan_count * 2.0
        join_cost = metrics.join_count * 5.0
        aggregate_cost = metrics.aggregate_count * 3.0
        sort_cost = 10.0 if metrics.has_order_by and not metrics.has_limit else 0.0
        
        total_cost = base_cost + scan_cost + join_cost + aggregate_cost + sort_cost
        
        # Normalize to a scale
        if total_cost < 10:
            cost_category = "low"
        elif total_cost < 30:
            cost_category = "medium"
        else:
            cost_category = "high"
        
        return {
            'total_cost': total_cost,
            'cost_category': cost_category,
            'breakdown': {
                'base_cost': base_cost,
                'scan_cost': scan_cost,
                'join_cost': join_cost,
                'aggregate_cost': aggregate_cost,
                'sort_cost': sort_cost
            },
            'recommendations': [
                "Add LIMIT clause" if not metrics.has_limit else None,
                "Optimize JOIN order" if metrics.join_count > 2 else None,
                "Consider indexing" if metrics.table_scan_count > 3 else None
            ]
        }


class QueryCache:
    """Simple query result cache for performance improvement."""
    
    def __init__(self, max_size: int = 1000, ttl_seconds: int = 3600):
        """
        Initialize query cache.
        
        Args:
            max_size: Maximum number of cached queries.
            ttl_seconds: Time to live for cached results.
        """
        self.max_size = max_size
        self.ttl_seconds = ttl_seconds
        self._cache: Dict[str, Dict[str, Any]] = {}
        self.logger = logging.getLogger(__name__)
    
    def get(self, query_hash: str) -> Optional[QueryResult]:
        """Get cached query result."""
        if query_hash in self._cache:
            cache_entry = self._cache[query_hash]
            
            # Check if cache entry is still valid
            import time
            if time.time() - cache_entry['timestamp'] < self.ttl_seconds:
                self.logger.debug(f"Cache hit for query hash: {query_hash[:8]}...")
                return cache_entry['result']
            else:
                # Remove expired entry
                del self._cache[query_hash]
                self.logger.debug(f"Cache entry expired for query hash: {query_hash[:8]}...")
        
        return None
    
    def set(self, query_hash: str, result: QueryResult) -> None:
        """Cache query result."""
        import time
        
        # Remove oldest entries if cache is full
        if len(self._cache) >= self.max_size:
            oldest_key = min(self._cache.keys(), 
                           key=lambda k: self._cache[k]['timestamp'])
            del self._cache[oldest_key]
        
        self._cache[query_hash] = {
            'result': result,
            'timestamp': time.time()
        }
        
        self.logger.debug(f"Cached result for query hash: {query_hash[:8]}...")
    
    def clear(self) -> None:
        """Clear all cached results."""
        self._cache.clear()
        self.logger.info("Query cache cleared")
    
    def get_stats(self) -> Dict[str, Any]:
        """Get cache statistics."""
        return {
            'cache_size': len(self._cache),
            'max_size': self.max_size,
            'ttl_seconds': self.ttl_seconds
        }


# Global instances
query_optimizer = SnowflakeQueryOptimizer()
query_cache = QueryCache()


def optimize_sql_query(sql: str, schema_context: Optional[SchemaContext] = None,
                      optimization_level: OptimizationLevel = OptimizationLevel.MODERATE) -> str:
    """
    Optimize SQL query using global optimizer.
    
    Args:
        sql: SQL query to optimize.
        schema_context: Optional schema context.
        optimization_level: Level of optimization.
        
    Returns:
        Optimized SQL query.
    """
    return query_optimizer.optimize_query(sql, schema_context, optimization_level)


def analyze_query_performance(sql: str, schema_context: Optional[SchemaContext] = None) -> PerformanceMetrics:
    """
    Analyze query performance using global optimizer.
    
    Args:
        sql: SQL query to analyze.
        schema_context: Optional schema context.
        
    Returns:
        Performance metrics.
    """
    return query_optimizer.analyze_performance(sql, schema_context)