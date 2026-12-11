"""
Streamlit chat application using MCP Streamable HTTP + Bearer-token authentication,
with a Retry button and clearer authentication errors.

Expected .env:
    OPENAI_API_KEY=...
    OPENAI_MODEL=gpt-4.1-mini
    MCP_URL=http://127.0.0.1:8000/mcp
    MCP_BEARER_TOKEN=...

This connects to an already-running Streamable HTTP MCP server.
"""

import asyncio
import os
from pathlib import Path
from typing import Any, Optional

import httpx
import streamlit as st
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.tools import StructuredTool
from langchain_openai import ChatOpenAI
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client
from pydantic import Field, create_model

load_dotenv()

PROJECT_DIR = Path(__file__).resolve().parent
MCP_URL = os.getenv("MCP_URL", "http://127.0.0.1:8000/mcp")
MCP_BEARER_TOKEN = os.getenv("MCP_BEARER_TOKEN")
OPENAI_API_KEY = os.getenv("OPENAI_API_KEY")
OPENAI_MODEL = os.getenv("OPENAI_MODEL", "gpt-4.1-mini")


def exception_text(exc: BaseException) -> str:
    """Flatten nested ExceptionGroup errors so useful root causes are visible."""
    parts = [f"{type(exc).__name__}: {exc}"]
    nested = getattr(exc, "exceptions", None)
    if nested:
        for child in nested:
            parts.append(exception_text(child))
    cause = getattr(exc, "__cause__", None)
    if cause and cause is not exc:
        parts.append(exception_text(cause))
    return " | ".join(dict.fromkeys(part for part in parts if part))


def friendly_error(exc: BaseException) -> tuple[str, bool]:
    """Return a user-facing error and whether retrying without changes may help."""
    details = exception_text(exc)
    lowered = details.lower()
    if not MCP_BEARER_TOKEN:
        return (
            "Authentication configuration error: `MCP_BEARER_TOKEN` is missing. "
            "Add it to your `.env` file and restart Streamlit.",
            False,
        )

    if any(
        term in lowered
        for term in (
            "401",
            "unauthorized",
            "invalid token",
            "invalid bearer",
            "authentication failed",
            "authentication error",
            "mcp_auth_rejected",
        )
    ) or ("mcperror" in lowered and "server returned an error response" in lowered):
        return (
            "🔐 **You are not authorized to access this MCP server.** "
            "Authentication was rejected because the Bearer token may be invalid, "
            "expired, or different from the token configured on the server. "
            "Check `MCP_BEARER_TOKEN` in both the Streamlit application's `.env` "
            "and the MCP server configuration, then restart both processes. "
            "This request will not be retried automatically; correct the token first. "
            "Do not paste your token into chat or logs.\n\n"
            f"Technical detail: `{details}`",
            False,
        )

    if any(
        term in lowered
        for term in ("403", "forbidden", "insufficient scope", "permission denied")
    ):
        return (
            "⛔ **MCP access denied (403 Forbidden).** "
            "The token may be valid, but it does not have the permission required "
            "for this operation. Check the server's configured scopes and tool-level "
            "authorization.\n\n"
            f"Technical detail: `{details}`",
            False,
        )

    if any(
        term in lowered
        for term in (
            "connection refused",
            "connecterror",
            "connect error",
            "timeout",
            "timed out",
            "temporarily unavailable",
            "connection reset",
            "server disconnected",
        )
    ):
        return (
            "🌐 **Could not reach the MCP server.** Check that `server.py` is running "
            "with Streamable HTTP enabled, and that `MCP_URL` matches the server "
            "endpoint. You can retry after fixing the connection.\n\n"
            f"Technical detail: `{details}`",
            True,
        )

    return (
        "⚠️ **The request failed.** You can retry it. If it fails again, check the "
        "MCP server terminal for the underlying error.\n\n"
        f"Technical detail: `{details}`",
        True,
    )


def json_schema_type(schema: dict[str, Any]) -> Any:
    schema_type = schema.get("type", "string")
    if isinstance(schema_type, list):
        non_null_types = [item for item in schema_type if item != "null"]
        schema_type = non_null_types[0] if non_null_types else "string"
    return {
        "string": str,
        "integer": int,
        "number": float,
        "boolean": bool,
        "object": dict[str, Any],
        "array": list[Any],
    }.get(schema_type, Any)


def make_args_model(tool_name: str, input_schema: dict[str, Any]):
    properties = input_schema.get("properties", {}) or {}
    required = set(input_schema.get("required", []) or [])
    fields: dict[str, Any] = {}
    for field_name, field_schema in properties.items():
        annotation = json_schema_type(field_schema)
        description = field_schema.get("description", "")
        if field_name in required:
            fields[field_name] = (annotation, Field(..., description=description))
        else:
            fields[field_name] = (
                Optional[annotation],
                Field(
                    default=field_schema.get("default", None), description=description
                ),
            )
    safe_name = "".join(ch if ch.isalnum() else "_" for ch in tool_name)
    return create_model(f"{safe_name.title()}Args", **fields)


def result_to_text(result: Any) -> str:
    content_items = getattr(result, "content", None) or []
    text_parts = [getattr(item, "text", None) for item in content_items]
    text_parts = [part for part in text_parts if part]
    if text_parts:
        text = "\n".join(text_parts)
    else:
        structured = getattr(result, "structuredContent", None)
        if structured is None:
            structured = getattr(result, "structured_content", None)
        text = str(structured if structured is not None else result)

    if getattr(result, "isError", False) or getattr(result, "is_error", False):
        raise RuntimeError(f"MCP tool execution failed: {text}")
    return text


async def run_agent_with_http(history: list[dict[str, str]]) -> str:
    if not MCP_BEARER_TOKEN:
        raise RuntimeError("MCP_BEARER_TOKEN is missing. Add it to your .env file.")

    if not OPENAI_API_KEY:
        raise RuntimeError("OPENAI_API_KEY is missing. Add it to your .env file.")

    headers = {"Authorization": f"Bearer {MCP_BEARER_TOKEN}"}
    async with httpx.AsyncClient(
        headers=headers,
        timeout=httpx.Timeout(30.0, read=300.0),
    ) as http_client:
        async with streamable_http_client(
            MCP_URL,
            http_client=http_client,
        ) as (read_stream, write_stream, _):
            async with ClientSession(
                read_stream,
                write_stream,
            ) as session:
                await session.initialize()
                print("MCP session initialized successfully.")

                tool_result = await session.list_tools()

                print("\nAvailable MCP tools:")

                langchain_tools = []

                for mcp_tool in tool_result.tools:
                    print("-", mcp_tool.name)
                    tool_name = mcp_tool.name

                    tool_description = (
                        getattr(mcp_tool, "description", None)
                        or f"Call the MCP tool named {tool_name}."
                    )

                    input_schema = (
                        getattr(mcp_tool, "input_schema", None)
                        or getattr(mcp_tool, "inputSchema", None)
                        or {"type": "object", "properties": {}}
                    )

                    args_model = make_args_model(
                        tool_name,
                        input_schema,
                    )

                    def make_coroutine(name: str):

                        async def call_mcp_tool(**kwargs: Any) -> str:
                            kwargs = {
                                key: value
                                for key, value in kwargs.items()
                                if value is not None
                            }

                            result = await session.call_tool(
                                name,
                                kwargs,
                            )

                            return result_to_text(result)

                        return call_mcp_tool

                    langchain_tools.append(
                        StructuredTool(
                            name=tool_name,
                            description=tool_description,
                            args_schema=args_model,
                            coroutine=make_coroutine(tool_name),
                        )
                    )
                model = ChatOpenAI(
                    model=OPENAI_MODEL,
                    api_key=OPENAI_API_KEY,
                    temperature=0,
                )

                agent = create_agent(
                    model,
                    langchain_tools,
                )

                result = await agent.ainvoke({"messages": history})

                messages = result.get("messages", [])

                for message in reversed(messages):
                    if getattr(message, "type", None) == "ai":
                        content = getattr(message, "content", "")

                        if isinstance(content, str):
                            return content

                        if isinstance(content, list):
                            parts = []
                            for part in content:

                                if isinstance(part, dict) and part.get("text"):
                                    parts.append(part["text"])

                                elif isinstance(part, str):
                                    parts.append(part)

                            if parts:
                                return "\n".join(parts)
                return "The agent completed, but no text response was returned."


st.set_page_config(page_title="Company MCP Assistant", page_icon="💬")
st.title("Company Management Assistant")
st.caption("Streamlit → LangChain → MCP Streamable HTTP → MySQL")


if "messages" not in st.session_state:
    st.session_state.messages = []
if "last_failed_prompt" not in st.session_state:
    st.session_state.last_failed_prompt = None
if "retry_requested" not in st.session_state:
    st.session_state.retry_requested = False


with st.sidebar:
    st.subheader("Connection")
    st.write(f"MCP endpoint: `{MCP_URL}`")
    st.write(
        "Bearer token: configured" if MCP_BEARER_TOKEN else "Bearer token: missing"
    )
    if st.button("Clear chat history"):
        st.session_state.messages = []
        st.session_state.last_failed_prompt = None
        st.session_state.retry_requested = False
        st.rerun()

for message in st.session_state.messages:
    with st.chat_message(message["role"]):
        st.markdown(message["content"])

user_prompt = st.chat_input(
    "Ask about employees, departments, projects, tasks, or invoices..."
)
prompt_to_run = None

if user_prompt:
    st.session_state.messages.append({"role": "user", "content": user_prompt})
    st.session_state.last_failed_prompt = None
    prompt_to_run = user_prompt
elif st.session_state.retry_requested and st.session_state.last_failed_prompt:
    prompt_to_run = st.session_state.last_failed_prompt
    st.session_state.retry_requested = False

if prompt_to_run:
    # Re-render the user's prompt in this run when it came from the input or retry.
    if user_prompt:
        with st.chat_message("user"):
            st.markdown(user_prompt)

    with st.chat_message("assistant"):
        with st.spinner("Connecting to MCP and processing your request..."):
            try:
                answer = asyncio.run(run_agent_with_http(st.session_state.messages))
                st.markdown(answer)
                st.session_state.messages.append(
                    {"role": "assistant", "content": answer}
                )
                st.session_state.last_failed_prompt = None
            except Exception as exc:
                answer, retryable = friendly_error(exc)
                st.error(answer)
                if retryable:
                    st.session_state.last_failed_prompt = prompt_to_run
                else:
                    st.session_state.last_failed_prompt = None

if st.session_state.last_failed_prompt:
    st.warning(
        "The previous request failed. Fix the issue first, then retry the same question."
    )
    if st.button("Retry last request", type="primary"):
        st.session_state.retry_requested = True
        st.rerun()
