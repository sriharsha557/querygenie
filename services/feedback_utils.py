"""
Feedback collection and management utilities.

This module handles storing, retrieving, and analyzing user feedback
for continuous improvement of the NL2SQL system.
"""

import logging
import json
from datetime import datetime, timedelta
from typing import List, Dict, Optional, Any
import uuid

from services.models import (
    FeedbackData, FeedbackRecord, FeedbackAnalytics, 
    DateRange, ConnectionConfig, QueryResult
)
from services.interfaces import FeedbackManagerInterface
from services.snowflake_connector import SnowflakeConnector
from services.connection_factory import get_default_connector
from services.utils import generate_query_id, hash_query


class FeedbackManager(FeedbackManagerInterface):
    """
    Manages user feedback collection and storage.
    """
    
    def __init__(self, connector: Optional[SnowflakeConnector] = None):
        """
        Initialize feedback manager.
        
        Args:
            connector: Optional Snowflake connector. Uses default if None.
        """
        self.connector = connector or get_default_connector()
        self.logger = logging.getLogger(__name__)
        self.feedback_table = "feedback_log"
    
    def store_feedback(self, feedback: FeedbackData) -> bool:
        """
        Store user feedback in Snowflake.
        
        Args:
            feedback: Feedback data to store.
            
        Returns:
            True if storage successful, False otherwise.
        """
        try:
            # Generate ID if not provided
            feedback_id = feedback.query_id or str(uuid.uuid4())
            
            # Prepare data for insertion
            insert_sql = f"""
            INSERT INTO {self.feedback_table} (
                id, nl_query, generated_sql, rating, comment,
                execution_success, user_id, session_id, timestamp,
                query_hash, confidence_score
            ) VALUES (
                '{feedback_id}',
                '{self._escape_sql_string(feedback.nl_query)}',
                '{self._escape_sql_string(feedback.generated_sql)}',
                {feedback.rating},
                {f"'{self._escape_sql_string(feedback.comment)}'" if feedback.comment else 'NULL'},
                {str(feedback.execution_success).upper()},
                {f"'{feedback.user_id}'" if feedback.user_id else 'NULL'},
                {f"'{feedback.session_id}'" if feedback.session_id else 'NULL'},
                '{feedback.timestamp.isoformat()}',
                '{hash_query(feedback.nl_query)}',
                NULL
            )
            """
            
            result = self.connector.execute_query(insert_sql)
            
            if result.success:
                self.logger.info(f"Stored feedback for query: {feedback.nl_query[:50]}...")
                return True
            else:
                self.logger.error(f"Failed to store feedback: {result.error}")
                return False
                
        except Exception as e:
            self.logger.error(f"Error storing feedback: {str(e)}")
            return False
    
    def _escape_sql_string(self, value: str) -> str:
        """Escape string for SQL insertion."""
        if value is None:
            return ""
        return value.replace("'", "''").replace("\\", "\\\\")
    
    def export_feedback_data(self, date_range: DateRange) -> List[FeedbackRecord]:
        """
        Export feedback data for analysis.
        
        Args:
            date_range: Date range for feedback export.
            
        Returns:
            List of feedback records.
        """
        try:
            export_sql = f"""
            SELECT 
                id, nl_query, generated_sql, rating, comment,
                execution_success, user_id, session_id, timestamp,
                query_hash, confidence_score
            FROM {self.feedback_table}
            WHERE timestamp BETWEEN '{date_range.start_date.isoformat()}' 
                                AND '{date_range.end_date.isoformat()}'
            ORDER BY timestamp DESC
            """
            
            result = self.connector.execute_query(export_sql)
            
            if not result.success:
                self.logger.error(f"Failed to export feedback data: {result.error}")
                return []
            
            records = []
            for _, row in result.data.iterrows():
                feedback_data = FeedbackData(
                    query_id=row['ID'],
                    nl_query=row['NL_QUERY'],
                    generated_sql=row['GENERATED_SQL'],
                    rating=row['RATING'],
                    comment=row.get('COMMENT'),
                    timestamp=datetime.fromisoformat(row['TIMESTAMP']),
                    user_id=row.get('USER_ID'),
                    session_id=row.get('SESSION_ID'),
                    execution_success=row.get('EXECUTION_SUCCESS', True)
                )
                
                record = FeedbackRecord(
                    id=row['ID'],
                    feedback_data=feedback_data,
                    created_at=datetime.fromisoformat(row['TIMESTAMP'])
                )
                records.append(record)
            
            self.logger.info(f"Exported {len(records)} feedback records")
            return records
            
        except Exception as e:
            self.logger.error(f"Error exporting feedback data: {str(e)}")
            return []
    
    def analyze_feedback_trends(self) -> FeedbackAnalytics:
        """
        Analyze feedback trends and patterns.
        
        Returns:
            Feedback analytics summary.
        """
        try:
            analytics_sql = f"""
            SELECT 
                COUNT(*) as total_feedback,
                SUM(CASE WHEN rating > 0 THEN 1 ELSE 0 END) as positive_feedback,
                SUM(CASE WHEN rating < 0 THEN 1 ELSE 0 END) as negative_feedback,
                AVG(rating) as average_rating
            FROM {self.feedback_table}
            WHERE timestamp >= DATEADD('day', -30, CURRENT_TIMESTAMP())
            """
            
            result = self.connector.execute_query(analytics_sql)
            
            if not result.success or result.data.empty:
                return FeedbackAnalytics(
                    total_feedback=0,
                    positive_feedback=0,
                    negative_feedback=0,
                    average_rating=0.0,
                    common_issues=[],
                    improvement_suggestions=[]
                )
            
            row = result.data.iloc[0]
            
            # Get common issues from negative feedback
            common_issues = self._get_common_issues()
            
            # Generate improvement suggestions
            improvement_suggestions = self._generate_improvement_suggestions(row)
            
            return FeedbackAnalytics(
                total_feedback=int(row['TOTAL_FEEDBACK']),
                positive_feedback=int(row['POSITIVE_FEEDBACK']),
                negative_feedback=int(row['NEGATIVE_FEEDBACK']),
                average_rating=float(row['AVERAGE_RATING']),
                common_issues=common_issues,
                improvement_suggestions=improvement_suggestions
            )
            
        except Exception as e:
            self.logger.error(f"Error analyzing feedback trends: {str(e)}")
            return FeedbackAnalytics(
                total_feedback=0,
                positive_feedback=0,
                negative_feedback=0,
                average_rating=0.0,
                common_issues=[],
                improvement_suggestions=[]
            )
    
    def _get_common_issues(self) -> List[str]:
        """Get common issues from negative feedback comments."""
        try:
            issues_sql = f"""
            SELECT comment, COUNT(*) as frequency
            FROM {self.feedback_table}
            WHERE rating < 0 AND comment IS NOT NULL
            AND timestamp >= DATEADD('day', -30, CURRENT_TIMESTAMP())
            GROUP BY comment
            ORDER BY frequency DESC
            LIMIT 5
            """
            
            result = self.connector.execute_query(issues_sql)
            
            if result.success and not result.data.empty:
                return [row['COMMENT'] for _, row in result.data.iterrows()]
            
        except Exception as e:
            self.logger.warning(f"Error getting common issues: {str(e)}")
        
        return []
    
    def _generate_improvement_suggestions(self, analytics_row: Any) -> List[str]:
        """Generate improvement suggestions based on analytics."""
        suggestions = []
        
        total = analytics_row['TOTAL_FEEDBACK']
        positive = analytics_row['POSITIVE_FEEDBACK']
        avg_rating = analytics_row['AVERAGE_RATING']
        
        if total > 0:
            positive_rate = positive / total
            
            if positive_rate < 0.7:
                suggestions.append("Focus on improving query accuracy")
            
            if avg_rating < 0.5:
                suggestions.append("Review and enhance system prompts")
            
            if total < 50:
                suggestions.append("Collect more user feedback for better insights")
        
        return suggestions
    
    def get_feedback_by_query_hash(self, query_hash: str) -> List[FeedbackData]:
        """
        Get all feedback for a specific query hash.
        
        Args:
            query_hash: Hash of the natural language query.
            
        Returns:
            List of feedback data for the query.
        """
        try:
            query_sql = f"""
            SELECT 
                id, nl_query, generated_sql, rating, comment,
                execution_success, user_id, session_id, timestamp
            FROM {self.feedback_table}
            WHERE query_hash = '{query_hash}'
            ORDER BY timestamp DESC
            """
            
            result = self.connector.execute_query(query_sql)
            
            if not result.success:
                return []
            
            feedback_list = []
            for _, row in result.data.iterrows():
                feedback = FeedbackData(
                    query_id=row['ID'],
                    nl_query=row['NL_QUERY'],
                    generated_sql=row['GENERATED_SQL'],
                    rating=row['RATING'],
                    comment=row.get('COMMENT'),
                    timestamp=datetime.fromisoformat(row['TIMESTAMP']),
                    user_id=row.get('USER_ID'),
                    session_id=row.get('SESSION_ID'),
                    execution_success=row.get('EXECUTION_SUCCESS', True)
                )
                feedback_list.append(feedback)
            
            return feedback_list
            
        except Exception as e:
            self.logger.error(f"Error getting feedback by query hash: {str(e)}")
            return []
    
    def get_user_feedback_history(self, user_id: str, limit: int = 50) -> List[FeedbackData]:
        """
        Get feedback history for a specific user.
        
        Args:
            user_id: User identifier.
            limit: Maximum number of records to return.
            
        Returns:
            List of user's feedback data.
        """
        try:
            history_sql = f"""
            SELECT 
                id, nl_query, generated_sql, rating, comment,
                execution_success, user_id, session_id, timestamp
            FROM {self.feedback_table}
            WHERE user_id = '{user_id}'
            ORDER BY timestamp DESC
            LIMIT {limit}
            """
            
            result = self.connector.execute_query(history_sql)
            
            if not result.success:
                return []
            
            feedback_list = []
            for _, row in result.data.iterrows():
                feedback = FeedbackData(
                    query_id=row['ID'],
                    nl_query=row['NL_QUERY'],
                    generated_sql=row['GENERATED_SQL'],
                    rating=row['RATING'],
                    comment=row.get('COMMENT'),
                    timestamp=datetime.fromisoformat(row['TIMESTAMP']),
                    user_id=row.get('USER_ID'),
                    session_id=row.get('SESSION_ID'),
                    execution_success=row.get('EXECUTION_SUCCESS', True)
                )
                feedback_list.append(feedback)
            
            return feedback_list
            
        except Exception as e:
            self.logger.error(f"Error getting user feedback history: {str(e)}")
            return []
    
    def create_feedback_table(self) -> bool:
        """
        Create the feedback table if it doesn't exist.
        
        Returns:
            True if table creation successful, False otherwise.
        """
        try:
            # Read SQL from file
            with open('etl/create_feedback_table.sql', 'r') as f:
                create_sql = f.read()
            
            # Execute table creation
            result = self.connector.execute_query(create_sql)
            
            if result.success:
                self.logger.info("Feedback table created successfully")
                return True
            else:
                self.logger.error(f"Failed to create feedback table: {result.error}")
                return False
                
        except Exception as e:
            self.logger.error(f"Error creating feedback table: {str(e)}")
            return False


# Global feedback manager instance
feedback_manager = FeedbackManager()


def store_user_feedback(feedback: FeedbackData) -> bool:
    """
    Store user feedback using global manager.
    
    Args:
        feedback: Feedback data to store.
        
    Returns:
        True if storage successful, False otherwise.
    """
    return feedback_manager.store_feedback(feedback)


def get_feedback_analytics() -> FeedbackAnalytics:
    """
    Get feedback analytics using global manager.
    
    Returns:
        Feedback analytics summary.
    """
    return feedback_manager.analyze_feedback_trends()


def export_feedback_for_date_range(start_date: datetime, end_date: datetime) -> List[FeedbackRecord]:
    """
    Export feedback for a date range using global manager.
    
    Args:
        start_date: Start date for export.
        end_date: End date for export.
        
    Returns:
        List of feedback records.
    """
    date_range = DateRange(start_date=start_date, end_date=end_date)
    return feedback_manager.export_feedback_data(date_range)