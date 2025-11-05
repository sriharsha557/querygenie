# 🧞‍♂️ QueryGenie - AI-Powered NL2SQL for Snowflake

[![Python 3.8+](https://img.shields.io/badge/python-3.8+-blue.svg)](https://www.python.org/downloads/)
[![Streamlit](https://img.shields.io/badge/streamlit-1.28+-red.svg)](https://streamlit.io/)
[![License: MIT](https://img.shields.io/badge/License-MIT-yellow.svg)](https://opensource.org/licenses/MIT)

QueryGenie is an AI-powered Streamlit application that enables users to query Snowflake databases using natural language. It leverages schema metadata, vector search, and Large Language Models (LLMs) to generate, execute, and explain SQL queries while collecting user feedback for continuous improvement.

## 🎯 **Key Features**

- 🧠 **Natural Language to SQL**: Ask questions in plain English, get SQL answers
- ⚡ **Multiple AI Providers**: Supports OpenAI, Azure OpenAI, and Groq
- 📊 **Auto Schema Discovery**: Automatically learns your database structure  
- 🔍 **Query Optimization**: AI-powered performance analysis and suggestions
- 💬 **Feedback System**: Continuous improvement through user ratings
- 🔧 **Developer Mode**: Detailed query analysis and debugging tools
- 📥 **Export Results**: Download query results as CSV
- 🏗️ **Modular Architecture**: Clean, extensible codebase with comprehensive tests

## Project Structure

```
querygenie/
├── etl/                          # ETL and data processing components
│   └── __init__.py
├── services/                     # Core business logic and services
│   ├── __init__.py
│   ├── models.py                # Core data models and structures
│   ├── interfaces.py            # Abstract interfaces and contracts
│   ├── config.py                # Configuration management
│   └── utils.py                 # Common utility functions
├── requirements.txt             # Python dependencies
├── .env.template               # Environment variables template
└── README.md                   # This file
```

## Setup

1. **Clone the repository and install dependencies:**
   ```bash
   pip install -r requirements.txt
   ```

2. **Configure environment variables:**
   ```bash
   cp .env.template .env
   # Edit .env with your actual configuration values
   ```

3. **Required Environment Variables:**
   - `SNOWFLAKE_ACCOUNT`: Your Snowflake account identifier
   - `SNOWFLAKE_USER`: Snowflake username
   - `SNOWFLAKE_PASSWORD`: Snowflake password
   - `SNOWFLAKE_WAREHOUSE`: Snowflake warehouse name
   - `SNOWFLAKE_DATABASE`: Snowflake database name
   - `SNOWFLAKE_SCHEMA`: Snowflake schema name
   - `OPENAI_API_KEY`: OpenAI or Azure OpenAI API key

## Core Components

### Data Models (`services/models.py`)
- **SchemaMetadata**: Complete database schema information
- **QueryResult**: SQL execution results and metadata
- **FeedbackData**: User feedback for continuous improvement
- **ConnectionConfig**: Database connection configuration
- **AppConfig**: Application settings and configuration

### Interfaces (`services/interfaces.py`)
- **SchemaManagerInterface**: Schema ingestion and management
- **NL2SQLEngineInterface**: Natural language to SQL translation
- **QueryExecutorInterface**: SQL query execution
- **FeedbackManagerInterface**: Feedback collection and analysis
- **VectorDatabaseInterface**: Vector operations for enhanced understanding

### Configuration (`services/config.py`)
- Environment variable management
- Configuration validation
- Secure credential handling

### Utilities (`services/utils.py`)
- Query ID generation
- SQL sanitization
- Timing utilities
- Logging setup

## Development Status

This project has been implemented with core functionality complete. The following components are ready:

✅ **Project Structure**: Complete folder layout and organization
✅ **Core Data Models**: All essential data structures defined
✅ **Interface Definitions**: Abstract contracts for all major components
✅ **Configuration Management**: Environment variable handling and validation
✅ **Utility Functions**: Common helper functions and tools
✅ **Snowflake Connection**: Connection pooling, error handling, and query execution
✅ **Schema Ingestion**: Automated metadata extraction from Snowflake databases
✅ **LLM Description Generation**: AI-powered table and column descriptions
✅ **NL2SQL Translation**: Core natural language to SQL conversion engine
✅ **Query Optimization**: Performance analysis and optimization suggestions
✅ **Feedback System**: User feedback collection and analytics
✅ **Streamlit Interface**: Complete web application with query execution
✅ **Unit Tests**: Comprehensive test coverage for core components

## 🚀 **Quick Start**

### 1. **Clone the Repository**
```bash
git clone https://github.com/sriharsha557/querygenie.git
cd querygenie
```

### 2. **Set Up Virtual Environment**
```bash
python -m venv querygenie-env
# Windows
querygenie-env\Scripts\activate
# macOS/Linux  
source querygenie-env/bin/activate
```

### 3. **Install Dependencies**
```bash
pip install -r requirements.txt
```

### 4. **Configure Environment**
```bash
cp .env.template .env
# Edit .env with your credentials (see Configuration section below)
```

### 5. **Run QueryGenie**
```bash
streamlit run app_v4.py
```

### 6. **Access the Application**
Open your browser to `http://localhost:8501`

## ⚙️ **Configuration**

Create a `.env` file with your credentials:

### **Option 1: Using Groq (Recommended - Fast & Free)**
```bash
# Groq Configuration (Fast and generous free tier)
GROQ_API_KEY=your_groq_api_key_here
GROQ_MODEL_NAME=llama-3.3-70b-versatile

# Snowflake Configuration  
SNOWFLAKE_ACCOUNT=your_account_identifier
SNOWFLAKE_USER=your_username
SNOWFLAKE_PASSWORD=your_password
SNOWFLAKE_WAREHOUSE=your_warehouse
SNOWFLAKE_DATABASE=your_database
SNOWFLAKE_SCHEMA=your_schema
```

### **Option 2: Using OpenAI**
```bash
# OpenAI Configuration
OPENAI_API_KEY=your_openai_api_key
OPENAI_MODEL_NAME=gpt-4

# Snowflake Configuration (same as above)
SNOWFLAKE_ACCOUNT=your_account_identifier
# ... rest of Snowflake config
```

### **Option 3: Using Azure OpenAI**
```bash
# Azure OpenAI Configuration
OPENAI_API_KEY=your_azure_openai_key
OPENAI_API_BASE=https://your-resource.openai.azure.com/
OPENAI_API_VERSION=2023-12-01-preview
OPENAI_MODEL_NAME=gpt-4

# Snowflake Configuration (same as above)
```

## 💡 **Example Queries**

Try asking QueryGenie these natural language questions:

```
"Show me all the tables in my database"
"What are the top 10 customers by total sales?"
"How many orders were placed last month?"
"Find customers who haven't ordered in 90 days"
"What's the average order value by region?"
"Show me the most popular products this year"
```

## 🏗️ **Architecture**

QueryGenie follows a modular architecture:

```
querygenie/
├── app_v4.py                    # Main Streamlit application
├── services/                    # Core business logic
│   ├── sql_generator_v2.py     # NL2SQL translation engine
│   ├── snowflake_connector.py  # Database connection management
│   ├── feedback_utils.py       # User feedback system
│   ├── query_optimizer.py      # Performance optimization
│   └── config.py               # Configuration management
├── etl/                         # Data processing
│   ├── schema_ingestion_v8.py  # Schema metadata extraction
│   └── description_generator_v2.py # AI-powered descriptions
└── tests/                       # Comprehensive test suite
```

## 🧪 **Testing**

Run the test suite:
```bash
pytest tests/ -v
```

Run with coverage:
```bash
pytest tests/ --cov=services --cov=etl --cov-report=html
```

## 🤝 **Contributing**

1. Fork the repository
2. Create a feature branch (`git checkout -b feature/amazing-feature`)
3. Commit your changes (`git commit -m 'Add amazing feature'`)
4. Push to the branch (`git push origin feature/amazing-feature`)
5. Open a Pull Request

## 📄 **License**

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## 🙏 **Acknowledgments**

- Built with [Streamlit](https://streamlit.io/) for the web interface
- Powered by [Snowflake](https://www.snowflake.com/) for data warehousing
- AI capabilities from [OpenAI](https://openai.com/), [Groq](https://groq.com/), and [Azure OpenAI](https://azure.microsoft.com/en-us/products/ai-services/openai-service)
- Inspired by the growing need for accessible data analytics tools

## Contributing

This project follows a specification-driven development approach. Please refer to the requirements and design documents in `.kiro/specs/querygenie-nl2sql/` for detailed implementation guidelines.

## License

[Add your license information here]