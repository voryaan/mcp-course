# mcp-course

SetUp:-

1. uv init
2. uv venv --python 3.13.9
3. source .venv/bin/activate
4. uv add langchain langchain-mcp-adapters langchain-openai langgraph "mcp[cli]" mysql-connector-python python-dotenv streamlit
5. uv sync
6. uv run python -c "import langchain, langgraph, streamlit, mysql.connector; print('Installation successful!')"
