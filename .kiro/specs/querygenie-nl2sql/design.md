# QueryGenie NL2SQL Design Document

## Overview

QueryGenie is a Streamlit-based application that translates natural language queries into Snowflake SQL using AI/ML techniques. The system consists of a web interface, schema ingestion pipeline, NL2SQL translation engine, feedback collection system, and optional vector database for enhanced query understanding.

## Architecture

### High-Level Architecture

```mermaid
graph TB
    UI[Streamlit Interface] --> API[Application Layer]
    API --> NL2SQL[NL2SQL Engine]
    API --> Schema[Schema Manager]
    API --> Feedback[Feedback System]
    
    NL2SQL --> LLM[OpenAI/Azure LLM]
    NL2SQL --> Vector[Vector Database]
    
    Schema --> SF[Snowflake Database]
    Feedback --> SF
    
    Vector --> Embeddings[Embedding Store]
    
    subgraph "External Services"
        LLM
        SF
    end
    
    subgraph "Core Components"
        API
        NL2SQL
        Schema
        Feedback
        Vector
    end
```

### Component Architecture

The application follows a modular architecture with clear separation of concerns:

- **Presentation Layer**: Streamlit web interface
- **Application Layer**: Core business logic and orchestration
- **Data Layer**: Snowflake integration and metadata storage
- **AI/ML Layer**: LLM integration and vector operations

## Components and Interfaces

### 1. Streamlit Interface (`app_v4.py`)

**Purpose**: Web-based user interface for query input and result display

**Key Features**:
- Natural language query input
- Schema selection sidebar
- SQL result display with formatting
- Feedback collection UI (thumbs up/down, comments)
- Developer mode toggle for SQL inspection

**Interface Methods**:
```python
def render_query_interface() -> None
def display_results(results: QueryResult) -> None
def collect_feedback(query_id: str) -> FeedbackData
def render_developer_mode(sql: str, metadata: dict) -> None
```

### 2. NL2SQL Engine (`services/sql_generator_v2.py`)

**Purpose**: Core translation logic from natural language to SQL

**Key Features**:
- LLM-powered query translation
- Schema context injection
- SQL validation and optimization
- Error handling and retry logic

**Interface Methods**:
```python
def translate_query(nl_query: str, schema_context: SchemaContext) -> SQLResult
def validate_sql(sql: str) -> ValidationResult
def optimize_query(sql: str) -> str
def explain_translation(nl_query: str, sql: str) -> str
```

### 3. Schema Manager (`etl/schema_ingestion_v8.py`)

**Purpose**: Extracts and manages Snowflake schema metadata

**Key Features**:
- Table and column discovery
- Relationship mapping (PK/FK)
- Description generation using LLMs
- Incremental schema updates

**Interface Methods**:
```python
def ingest_schema(connection: SnowflakeConnection) -> SchemaMetadata
def generate_descriptions(tables: List[Table]) -> Dict[str, str]
def update_schema_cache(metadata: SchemaMetadata) -> None
def get_schema_context(query: str) -> SchemaContext
```

### 4. Feedback System (`services/feedback_utils.py`)

**Purpose**: Collects and manages user feedback for continuous improvement

**Key Features**:
- Feedback storage in Snowflake
- Export functionality for retraining
- Analytics and reporting

**Interface Methods**:
```python
def store_feedback(feedback: FeedbackData) -> bool
def export_feedback_data(date_range: DateRange) -> List[FeedbackRecord]
def analyze_feedback_trends() -> FeedbackAnalytics
```

### 5. Vector Database (`services/vector_db_v2.py`)

**Purpose**: Handles embeddings and similarity search for enhanced query understanding

**Key Features**:
- Schema embedding generation
- Query similarity search
- Relationship discovery through embeddings

**Interface Methods**:
```python
def create_embeddings(text: str) -> List[float]
def store_schema_embeddings(schema: SchemaMetadata) -> None
def find_similar_queries(query: str, limit: int) -> List[SimilarQuery]
def get_relevant_tables(query: str) -> List[Table]
```

## Data Models

### Core Data Structures

```python
@dataclass
class SchemaMetadata:
    database: str
    schema: str
    tables: List[Table]
    relationships: List[Relationship]
    last_updated: datetime

@dataclass
class Table:
    name: str
    columns: List[Column]
    description: Optional[str]
    primary_keys: List[str]
    foreign_keys: List[ForeignKey]

@dataclass
class Column:
    name: str
    data_type: str
    nullable: bool
    description: Optional[str]

@dataclass
class QueryResult:
    sql: str
    data: pd.DataFrame
    execution_time: float
    row_count: int
    error: Optional[str]

@dataclass
class FeedbackData:
    query_id: str
    nl_query: str
    generated_sql: str
    rating: int  # 1 for thumbs up, -1 for thumbs down
    comment: Optional[str]
    timestamp: datetime
    user_id: Optional[str]
```

### Database Schema

**Feedback Table Structure**:
```sql
CREATE TABLE feedback_log (
    id STRING PRIMARY KEY,
    nl_query STRING NOT NULL,
    generated_sql STRING NOT NULL,
    rating INTEGER NOT NULL,
    comment STRING,
    execution_success BOOLEAN,
    timestamp TIMESTAMP_NTZ DEFAULT CURRENT_TIMESTAMP(),
    user_id STRING,
    session_id STRING
);
```

## Error Handling

### Error Categories and Responses

1. **Schema Connection Errors**
   - Retry with exponential backoff
   - Fallback to cached schema metadata
   - Clear error messages to user

2. **LLM API Errors**
   - Rate limiting handling
   - Fallback to simpler prompts
   - Graceful degradation of features

3. **SQL Generation Errors**
   - Syntax validation before execution
   - Suggestion of query refinements
   - Logging for improvement analysis

4. **Query Execution Errors**
   - Snowflake error translation
   - Query optimization suggestions
   - Permission error handling

### Error Recovery Strategies

```python
class ErrorHandler:
    def handle_schema_error(self, error: Exception) -> SchemaMetadata
    def handle_llm_error(self, error: Exception) -> str
    def handle_sql_error(self, error: Exception) -> SQLResult
    def suggest_query_fix(self, error: str, query: str) -> str
```

## Testing Strategy

### Unit Testing
- **Schema ingestion**: Mock Snowflake connections, test metadata extraction
- **NL2SQL translation**: Test with known query patterns and expected SQL outputs
- **Feedback system**: Test storage and retrieval operations
- **Vector operations**: Test embedding generation and similarity search

### Integration Testing
- **End-to-end query flow**: Natural language input to SQL execution
- **Snowflake connectivity**: Real database connection testing
- **LLM integration**: API call testing with various query types
- **UI components**: Streamlit interface testing

### Performance Testing
- **Query response time**: Measure translation and execution performance
- **Concurrent users**: Test system under multiple simultaneous sessions
- **Large schema handling**: Test with databases containing hundreds of tables
- **Memory usage**: Monitor resource consumption during operations

### Test Data Strategy
- **Synthetic schemas**: Create test databases with known structures
- **Query test cases**: Curated set of natural language queries with expected SQL
- **Edge cases**: Ambiguous queries, complex joins, aggregations
- **Error scenarios**: Invalid inputs, connection failures, permission issues

## Security Considerations

### Authentication and Authorization
- Secure credential storage using environment variables
- Snowflake role-based access control integration
- Session management for multi-user environments

### Data Protection
- No storage of sensitive query results
- Audit logging of all database access
- Encryption of feedback data containing query information

### Input Validation
- SQL injection prevention through parameterized queries
- Natural language input sanitization
- Rate limiting to prevent abuse

## Performance Optimization

### Caching Strategy
- Schema metadata caching with TTL
- Frequently used query pattern caching
- LLM response caching for similar queries

### Query Optimization
- Generated SQL analysis and optimization
- Snowflake-specific performance hints
- Query complexity assessment and warnings

### Scalability Considerations
- Stateless application design for horizontal scaling
- Database connection pooling
- Asynchronous processing for long-running operations