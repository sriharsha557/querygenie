# Requirements Document

## Introduction

QueryGenie is an AI-powered Streamlit application that enables users to query Snowflake databases using natural language. The system leverages schema metadata, vector search, and Large Language Models (LLMs) to generate, execute, and explain SQL queries while collecting user feedback for continuous improvement.

## Glossary

- **QueryGenie**: The AI-powered NL2SQL application system
- **NL2SQL**: Natural Language to SQL translation process
- **Schema_Metadata**: Database structure information including tables, columns, primary keys, foreign keys, and descriptions
- **Vector_Database**: Storage system for embeddings and relationship mappings
- **Feedback_System**: Component that collects and stores user interactions for model improvement
- **Streamlit_Interface**: Web-based user interface for the application
- **Snowflake_Connector**: Integration component for connecting to Snowflake databases

## Requirements

### Requirement 1

**User Story:** As a business analyst, I want to query Snowflake databases using natural language, so that I can access data without writing SQL code.

#### Acceptance Criteria

1. WHEN a user enters a natural language query, THE QueryGenie SHALL translate the input into valid Snowflake SQL syntax
2. THE QueryGenie SHALL execute the generated SQL against the connected Snowflake database
3. WHEN the SQL execution completes successfully, THE QueryGenie SHALL display the query results in a readable format
4. IF the natural language query is ambiguous, THEN THE QueryGenie SHALL prompt the user for clarification
5. THE QueryGenie SHALL support queries across multiple tables with proper join relationships

### Requirement 2

**User Story:** As a database administrator, I want the system to automatically ingest schema metadata, so that the NL2SQL translation is accurate and up-to-date.

#### Acceptance Criteria

1. THE QueryGenie SHALL extract table names, column names, data types, and constraints from Snowflake schemas
2. THE QueryGenie SHALL identify and store primary key and foreign key relationships
3. WHEN schema ingestion runs, THE QueryGenie SHALL generate descriptive metadata for tables and columns using LLMs
4. THE QueryGenie SHALL allow schema ingestion to be rerun when database structure changes
5. THE QueryGenie SHALL store schema metadata in a format accessible to the NL2SQL translation engine

### Requirement 3

**User Story:** As a data scientist, I want to provide feedback on generated queries, so that the system improves over time.

#### Acceptance Criteria

1. WHEN a SQL query is generated and executed, THE QueryGenie SHALL display thumbs up/down feedback options
2. THE QueryGenie SHALL allow users to provide text comments explaining feedback
3. THE QueryGenie SHALL store all feedback with associated query pairs in the Feedback_System
4. THE QueryGenie SHALL log the original natural language input, generated SQL, and user feedback
5. WHERE feedback export is requested, THE QueryGenie SHALL provide data in a format suitable for model retraining

### Requirement 4

**User Story:** As a developer, I want to inspect generated SQL and schema details, so that I can debug and optimize the system.

#### Acceptance Criteria

1. WHERE developer mode is enabled, THE QueryGenie SHALL display the generated SQL before execution
2. THE QueryGenie SHALL show schema metadata used in query generation
3. THE QueryGenie SHALL provide error details when SQL generation or execution fails
4. THE QueryGenie SHALL display performance metrics for query execution time
5. WHERE debugging is needed, THE QueryGenie SHALL show the reasoning process for SQL generation

### Requirement 5

**User Story:** As a system administrator, I want secure and scalable database connections, so that multiple users can access the system safely.

#### Acceptance Criteria

1. THE QueryGenie SHALL authenticate with Snowflake using secure credential management
2. THE QueryGenie SHALL handle multiple concurrent user sessions
3. THE QueryGenie SHALL validate user permissions before executing queries
4. THE QueryGenie SHALL log all database access attempts for security auditing
5. IF connection errors occur, THEN THE QueryGenie SHALL provide clear error messages without exposing sensitive information

### Requirement 6

**User Story:** As an end user, I want fast and accurate query responses, so that I can efficiently analyze data.

#### Acceptance Criteria

1. THE QueryGenie SHALL respond to natural language queries within 10 seconds under normal load
2. THE QueryGenie SHALL achieve at least 85% accuracy in SQL translation for common query patterns
3. THE QueryGenie SHALL optimize generated SQL for performance on Snowflake
4. WHEN query execution takes longer than 30 seconds, THE QueryGenie SHALL provide progress indicators
5. THE QueryGenie SHALL cache frequently used schema metadata to improve response times