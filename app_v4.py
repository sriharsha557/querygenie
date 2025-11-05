"""
QueryGenie - AI-Powered NL2SQL Streamlit Application

Main application interface for natural language to SQL translation
with Snowflake integration, schema ingestion, and feedback collection.
"""

import streamlit as st
import pandas as pd
from datetime import datetime, timedelta
import logging
from typing import Optional, Dict, Any
import uuid

# Configure logging
logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

# Import QueryGenie components
try:
    from services.config import get_app_config, get_snowflake_config, validate_config
    from services.connection_factory import get_default_connector, test_default_connection
    from services.models import FeedbackData, SchemaContext
    from etl.schema_ingestion_v8 import schema_manager
    from services.sql_generator_v2 import nl2sql_engine
    from services.feedback_utils import feedback_manager
    from services.query_optimizer import query_optimizer
    from services.utils import generate_session_id, format_execution_time
except ImportError as e:
    st.error(f"Failed to import QueryGenie components: {str(e)}")
    st.stop()


# Page configuration
st.set_page_config(
    page_title="QueryGenie - NL2SQL for Snowflake",
    page_icon="🧞‍♂️",
    layout="wide",
    initial_sidebar_state="expanded"
)

# Custom CSS
st.markdown("""
<style>
    .main-header {
        font-size: 2.5rem;
        font-weight: bold;
        color: #1f77b4;
        text-align: center;
        margin-bottom: 2rem;
    }
    .query-box {
        background-color: #f0f2f6;
        padding: 1rem;
        border-radius: 0.5rem;
        border-left: 4px solid #1f77b4;
        margin: 1rem 0;
    }
    .success-box {
        background-color: #d4edda;
        padding: 1rem;
        border-radius: 0.5rem;
        border-left: 4px solid #28a745;
        margin: 1rem 0;
    }
    .error-box {
        background-color: #f8d7da;
        padding: 1rem;
        border-radius: 0.5rem;
        border-left: 4px solid #dc3545;
        margin: 1rem 0;
    }
    .metric-card {
        background-color: white;
        padding: 1rem;
        border-radius: 0.5rem;
        box-shadow: 0 2px 4px rgba(0,0,0,0.1);
        text-align: center;
    }
</style>
""", unsafe_allow_html=True)


def initialize_session_state():
    """Initialize Streamlit session state variables."""
    if 'session_id' not in st.session_state:
        st.session_state.session_id = generate_session_id()
    
    if 'query_history' not in st.session_state:
        st.session_state.query_history = []
    
    if 'current_schema' not in st.session_state:
        st.session_state.current_schema = None
    
    if 'developer_mode' not in st.session_state:
        st.session_state.developer_mode = False
    
    if 'last_query_result' not in st.session_state:
        st.session_state.last_query_result = None


def check_configuration():
    """Check if the application is properly configured."""
    try:
        config_status = validate_config()
        if not config_status:
            st.error("❌ Configuration Error")
            st.markdown("""
            **Missing required configuration:**
            
            Please ensure the following environment variables are set:
            - `SNOWFLAKE_ACCOUNT`
            - `SNOWFLAKE_USER` 
            - `SNOWFLAKE_PASSWORD`
            - `SNOWFLAKE_WAREHOUSE`
            - `SNOWFLAKE_DATABASE`
            - `SNOWFLAKE_SCHEMA`
            - `OPENAI_API_KEY`
            
            Copy `.env.template` to `.env` and fill in your credentials.
            """)
            return False
        
        # Test Snowflake connection
        if not test_default_connection():
            st.error("❌ Snowflake Connection Failed")
            st.markdown("Please check your Snowflake credentials and network connectivity.")
            return False
        
        return True
        
    except Exception as e:
        st.error(f"❌ Configuration Error: {str(e)}")
        return False


def render_sidebar():
    """Render the application sidebar with navigation and settings."""
    st.sidebar.markdown("## 🧞‍♂️ QueryGenie")
    st.sidebar.markdown("*AI-Powered NL2SQL for Snowflake*")
    
    # Configuration status
    st.sidebar.markdown("### Configuration Status")
    
    try:
        # Check connection
        connection_status = test_default_connection()
        if connection_status:
            st.sidebar.success("✅ Snowflake Connected")
        else:
            st.sidebar.error("❌ Snowflake Disconnected")
        
        # Show connection info
        connector = get_default_connector()
        conn_info = connector.get_connection_info()
        
        with st.sidebar.expander("Connection Details"):
            st.write(f"**Account:** {conn_info.get('account', 'N/A')}")
            st.write(f"**Database:** {conn_info.get('database', 'N/A')}")
            st.write(f"**Schema:** {conn_info.get('schema', 'N/A')}")
            st.write(f"**Warehouse:** {conn_info.get('warehouse', 'N/A')}")
    
    except Exception as e:
        st.sidebar.error(f"Connection Error: {str(e)}")
    
    # Schema management
    st.sidebar.markdown("### Schema Management")
    
    if st.sidebar.button("🔄 Refresh Schema"):
        with st.spinner("Refreshing schema metadata..."):
            try:
                schema = schema_manager.refresh_schema_cache(force=True)
                st.session_state.current_schema = schema
                st.sidebar.success(f"Schema refreshed! Found {len(schema.tables)} tables.")
            except Exception as e:
                st.sidebar.error(f"Schema refresh failed: {str(e)}")
    
    # Display current schema info
    if st.session_state.current_schema:
        schema = st.session_state.current_schema
        st.sidebar.info(f"📊 {len(schema.tables)} tables loaded")
        
        with st.sidebar.expander("Schema Tables"):
            for table in schema.tables[:10]:  # Show first 10 tables
                st.write(f"• {table.name} ({len(table.columns)} cols)")
            if len(schema.tables) > 10:
                st.write(f"... and {len(schema.tables) - 10} more")
    
    # Settings
    st.sidebar.markdown("### Settings")
    
    st.session_state.developer_mode = st.sidebar.checkbox(
        "🔧 Developer Mode", 
        value=st.session_state.developer_mode,
        help="Show SQL generation details and performance metrics"
    )
    
    # Query history
    st.sidebar.markdown("### Recent Queries")
    
    if st.session_state.query_history:
        for i, query in enumerate(st.session_state.query_history[-5:]):
            with st.sidebar.expander(f"Query {len(st.session_state.query_history) - i}"):
                st.write(f"**Q:** {query['nl_query'][:50]}...")
                st.write(f"**Success:** {'✅' if query['success'] else '❌'}")
                if st.button(f"Rerun", key=f"rerun_{i}"):
                    st.session_state.rerun_query = query['nl_query']
                    st.experimental_rerun()
    else:
        st.sidebar.info("No queries yet")


def render_main_interface():
    """Render the main query interface."""
    st.markdown('<div class="main-header">🧞‍♂️ QueryGenie</div>', unsafe_allow_html=True)
    st.markdown("**Ask questions about your data in plain English, get SQL answers instantly!**")
    
    # Load schema if not already loaded
    if st.session_state.current_schema is None:
        with st.spinner("Loading schema metadata..."):
            try:
                schema = schema_manager.ingest_schema()
                st.session_state.current_schema = schema
                st.success(f"✅ Schema loaded! Found {len(schema.tables)} tables.")
            except Exception as e:
                st.error(f"❌ Failed to load schema: {str(e)}")
                return
    
    # Query input
    st.markdown("### 💬 Ask Your Question")
    
    # Handle rerun from sidebar
    default_query = ""
    if hasattr(st.session_state, 'rerun_query'):
        default_query = st.session_state.rerun_query
        delattr(st.session_state, 'rerun_query')
    
    nl_query = st.text_area(
        "Enter your question in natural language:",
        value=default_query,
        height=100,
        placeholder="Example: Show me the top 10 customers by total order value this year"
    )
    
    # Query examples
    with st.expander("💡 Example Questions"):
        examples = [
            "Show me all users who registered last month",
            "What are the top 5 products by sales revenue?",
            "How many orders were placed each day this week?",
            "Find customers who haven't placed an order in 90 days",
            "What's the average order value by customer segment?"
        ]
        
        for example in examples:
            if st.button(example, key=f"example_{hash(example)}"):
                st.session_state.example_query = example
                st.experimental_rerun()
    
    # Handle example selection
    if hasattr(st.session_state, 'example_query'):
        nl_query = st.session_state.example_query
        delattr(st.session_state, 'example_query')
    
    # Query execution
    col1, col2, col3 = st.columns([2, 1, 1])
    
    with col1:
        execute_query = st.button("🚀 Generate SQL", type="primary", disabled=not nl_query.strip())
    
    with col2:
        if st.button("🧹 Clear"):
            st.experimental_rerun()
    
    with col3:
        if st.button("📊 Analytics"):
            show_analytics()
    
    # Execute query if requested
    if execute_query and nl_query.strip():
        execute_nl2sql_query(nl_query.strip())


def execute_nl2sql_query(nl_query: str):
    """Execute natural language to SQL translation and query."""
    
    with st.spinner("🤖 Translating your question to SQL..."):
        try:
            # Get schema context
            schema_context = schema_manager.get_schema_context(
                nl_query, st.session_state.current_schema
            )
            
            # Generate SQL
            sql_result = nl2sql_engine.translate_query(nl_query, schema_context)
            
            # Display results
            display_sql_results(nl_query, sql_result, schema_context)
            
        except Exception as e:
            st.error(f"❌ Translation failed: {str(e)}")
            logger.error(f"NL2SQL translation error: {str(e)}")


def display_sql_results(nl_query: str, sql_result, schema_context: SchemaContext):
    """Display SQL generation and execution results."""
    
    # Show generated SQL
    st.markdown("### 📝 Generated SQL")
    
    if sql_result.validation.is_valid:
        st.markdown('<div class="success-box">', unsafe_allow_html=True)
        st.code(sql_result.sql, language='sql')
        st.markdown('</div>', unsafe_allow_html=True)
        
        # Show confidence score
        if sql_result.confidence_score:
            confidence_color = "green" if sql_result.confidence_score > 0.7 else "orange" if sql_result.confidence_score > 0.4 else "red"
            st.markdown(f"**Confidence Score:** <span style='color: {confidence_color}'>{sql_result.confidence_score:.2f}</span>", unsafe_allow_html=True)
    
    else:
        st.markdown('<div class="error-box">', unsafe_allow_html=True)
        st.error("❌ Generated SQL has validation errors:")
        for error in sql_result.validation.errors:
            st.write(f"• {error}")
        st.code(sql_result.sql, language='sql')
        st.markdown('</div>', unsafe_allow_html=True)
        return
    
    # Show warnings if any
    if sql_result.validation.warnings:
        st.warning("⚠️ Warnings:")
        for warning in sql_result.validation.warnings:
            st.write(f"• {warning}")
    
    # Execute SQL
    st.markdown("### 🎯 Query Results")
    
    with st.spinner("Executing SQL query..."):
        try:
            connector = get_default_connector()
            query_result = connector.execute_query(sql_result.sql)
            
            if query_result.success:
                # Display results
                st.success(f"✅ Query executed successfully! ({query_result.row_count} rows, {format_execution_time(query_result.execution_time)})")
                
                if not query_result.data.empty:
                    st.dataframe(query_result.data, use_container_width=True)
                    
                    # Download option
                    csv = query_result.data.to_csv(index=False)
                    st.download_button(
                        label="📥 Download CSV",
                        data=csv,
                        file_name=f"query_results_{datetime.now().strftime('%Y%m%d_%H%M%S')}.csv",
                        mime="text/csv"
                    )
                else:
                    st.info("Query executed successfully but returned no results.")
                
                # Store in session state for feedback
                st.session_state.last_query_result = {
                    'nl_query': nl_query,
                    'sql': sql_result.sql,
                    'success': True,
                    'execution_time': query_result.execution_time,
                    'row_count': query_result.row_count
                }
                
            else:
                st.error(f"❌ Query execution failed: {query_result.error}")
                st.session_state.last_query_result = {
                    'nl_query': nl_query,
                    'sql': sql_result.sql,
                    'success': False,
                    'error': query_result.error
                }
        
        except Exception as e:
            st.error(f"❌ Execution error: {str(e)}")
            logger.error(f"Query execution error: {str(e)}")
    
    # Show explanation
    if sql_result.explanation:
        with st.expander("💡 How this query works"):
            st.write(sql_result.explanation)
    
    # Developer mode details
    if st.session_state.developer_mode:
        show_developer_details(sql_result, schema_context)
    
    # Feedback collection
    collect_feedback(nl_query, sql_result.sql)
    
    # Add to query history
    add_to_query_history(nl_query, sql_result, query_result if 'query_result' in locals() else None)


def show_developer_details(sql_result, schema_context: SchemaContext):
    """Show developer mode details."""
    with st.expander("🔧 Developer Details"):
        
        col1, col2 = st.columns(2)
        
        with col1:
            st.markdown("**Schema Context:**")
            st.write(f"• Relevant tables: {len(schema_context.relevant_tables)}")
            for table in schema_context.relevant_tables:
                st.write(f"  - {table.name} ({len(table.columns)} columns)")
            
            st.write(f"• Relationships: {len(schema_context.relationships)}")
        
        with col2:
            st.markdown("**Query Analysis:**")
            
            # Performance analysis
            try:
                performance = query_optimizer.analyze_performance(sql_result.sql, schema_context)
                st.write(f"• Complexity: {performance.estimated_complexity}")
                st.write(f"• Table scans: {performance.table_scan_count}")
                st.write(f"• Joins: {performance.join_count}")
                st.write(f"• Has LIMIT: {performance.has_limit}")
                
                if performance.potential_issues:
                    st.write("**Potential Issues:**")
                    for issue in performance.potential_issues:
                        st.write(f"  - {issue}")
            
            except Exception as e:
                st.write(f"Performance analysis failed: {str(e)}")


def collect_feedback(nl_query: str, generated_sql: str):
    """Collect user feedback on the query result."""
    st.markdown("### 💭 How did we do?")
    
    col1, col2, col3 = st.columns([1, 1, 3])
    
    with col1:
        thumbs_up = st.button("👍 Good", key="thumbs_up")
    
    with col2:
        thumbs_down = st.button("👎 Needs Work", key="thumbs_down")
    
    with col3:
        feedback_comment = st.text_input("Optional comment:", placeholder="Tell us what could be better...")
    
    # Handle feedback submission
    if thumbs_up or thumbs_down:
        rating = 1 if thumbs_up else -1
        
        feedback_data = FeedbackData(
            query_id=str(uuid.uuid4()),
            nl_query=nl_query,
            generated_sql=generated_sql,
            rating=rating,
            comment=feedback_comment if feedback_comment else None,
            timestamp=datetime.now(),
            session_id=st.session_state.session_id,
            execution_success=st.session_state.last_query_result.get('success', True) if st.session_state.last_query_result else True
        )
        
        try:
            success = feedback_manager.store_feedback(feedback_data)
            if success:
                st.success("✅ Thank you for your feedback!")
            else:
                st.error("❌ Failed to save feedback")
        except Exception as e:
            st.error(f"❌ Feedback error: {str(e)}")


def add_to_query_history(nl_query: str, sql_result, query_result):
    """Add query to session history."""
    history_entry = {
        'timestamp': datetime.now(),
        'nl_query': nl_query,
        'sql': sql_result.sql,
        'success': query_result.success if query_result else sql_result.validation.is_valid,
        'execution_time': query_result.execution_time if query_result else 0,
        'row_count': query_result.row_count if query_result else 0
    }
    
    st.session_state.query_history.append(history_entry)
    
    # Keep only last 20 queries
    if len(st.session_state.query_history) > 20:
        st.session_state.query_history = st.session_state.query_history[-20:]


def show_analytics():
    """Show feedback analytics and system metrics."""
    st.markdown("### 📊 System Analytics")
    
    try:
        analytics = feedback_manager.analyze_feedback_trends()
        
        col1, col2, col3, col4 = st.columns(4)
        
        with col1:
            st.metric("Total Feedback", analytics.total_feedback)
        
        with col2:
            st.metric("Positive Feedback", analytics.positive_feedback)
        
        with col3:
            st.metric("Negative Feedback", analytics.negative_feedback)
        
        with col4:
            if analytics.total_feedback > 0:
                success_rate = (analytics.positive_feedback / analytics.total_feedback) * 100
                st.metric("Success Rate", f"{success_rate:.1f}%")
            else:
                st.metric("Success Rate", "N/A")
        
        # Show improvement suggestions
        if analytics.improvement_suggestions:
            st.markdown("**Improvement Suggestions:**")
            for suggestion in analytics.improvement_suggestions:
                st.write(f"• {suggestion}")
        
        # Show common issues
        if analytics.common_issues:
            st.markdown("**Common Issues:**")
            for issue in analytics.common_issues[:3]:
                st.write(f"• {issue}")
    
    except Exception as e:
        st.error(f"Failed to load analytics: {str(e)}")


def main():
    """Main application entry point."""
    
    # Initialize session state
    initialize_session_state()
    
    # Check configuration
    if not check_configuration():
        st.stop()
    
    # Render sidebar
    render_sidebar()
    
    # Render main interface
    render_main_interface()
    
    # Footer
    st.markdown("---")
    st.markdown(
        "<div style='text-align: center; color: #666;'>"
        "🧞‍♂️ QueryGenie - Powered by AI • Built with Streamlit"
        "</div>", 
        unsafe_allow_html=True
    )


if __name__ == "__main__":
    main()