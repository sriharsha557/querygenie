-- Create feedback table for storing user feedback on NL2SQL translations
-- This table stores user ratings and comments for continuous improvement

CREATE TABLE IF NOT EXISTS feedback_log (
    id STRING PRIMARY KEY,
    nl_query STRING NOT NULL,
    generated_sql STRING NOT NULL,
    rating INTEGER NOT NULL,
    comment STRING,
    execution_success BOOLEAN DEFAULT TRUE,
    execution_time_ms FLOAT,
    row_count INTEGER,
    timestamp TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(),
    user_id STRING,
    session_id STRING,
    schema_context VARIANT,
    confidence_score FLOAT,
    validation_errors VARIANT,
    query_hash STRING,
    created_at TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(),
    updated_at TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP()
);

-- Create indexes for better query performance
CREATE INDEX IF NOT EXISTS idx_feedback_timestamp ON feedback_log(timestamp);
CREATE INDEX IF NOT EXISTS idx_feedback_rating ON feedback_log(rating);
CREATE INDEX IF NOT EXISTS idx_feedback_user ON feedback_log(user_id);
CREATE INDEX IF NOT EXISTS idx_feedback_session ON feedback_log(session_id);
CREATE INDEX IF NOT EXISTS idx_feedback_hash ON feedback_log(query_hash);

-- Create a view for analytics
CREATE OR REPLACE VIEW feedback_analytics AS
SELECT 
    DATE_TRUNC('day', timestamp) as feedback_date,
    COUNT(*) as total_feedback,
    SUM(CASE WHEN rating > 0 THEN 1 ELSE 0 END) as positive_feedback,
    SUM(CASE WHEN rating < 0 THEN 1 ELSE 0 END) as negative_feedback,
    AVG(rating) as average_rating,
    AVG(confidence_score) as average_confidence,
    COUNT(DISTINCT user_id) as unique_users,
    COUNT(DISTINCT session_id) as unique_sessions
FROM feedback_log
GROUP BY DATE_TRUNC('day', timestamp)
ORDER BY feedback_date DESC;