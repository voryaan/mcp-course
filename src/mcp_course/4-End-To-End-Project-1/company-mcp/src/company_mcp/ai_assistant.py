import asyncio
import os
from typing import Any

import httpx
from dotenv import load_dotenv
from langchain.agents import create_agent
from langchain_core.tools import StructuredTool
from langchain_openai import ChatOpenAI
from mcp import ClientSession
from mcp.client.streamable_http import streamable_http_client

# from mcp import Client
from pydantic import Field, create_model

load_dotenv()


def python_type(json_type: str | None) -> type:
    """Map JSON Schema types to Python types."""
    return {
        "string": str,
        "integer": int,
        "number": float,
        "boolean": bool,
        "array": list[Any],
        "object": dict[str, Any],
    }.get(json_type, Any)


def get_input_schema(tool: Any) -> dict:
    """Read the input schema from an MCP tool."""
    schema = (
        getattr(tool, "inputSchema", None) or getattr(tool, "input_schema", None) or {}
    )
    if hasattr(schema, "model_dump"):
        schema = schema.model_dump(by_alias=True)

    return schema if isinstance(schema, dict) else {}


def make_tool_func(client: Any, tool_name: str):
    """Create an async function that invokes an MCP tool."""

    async def execute(**arguments):
        # Omit optional arguments that were not supplied.
        arguments = {
            key: value for key, value in arguments.items() if value is not None
        }

        result = await client.call_tool(tool_name, arguments)

        # Surface MCP tool errors instead of silently hiding them.
        if getattr(result, "isError", False):
            error_text = "\n".join(
                item.text for item in result.content if hasattr(item, "text")
            )
            raise RuntimeError(f"MCP tool '{tool_name}' failed: {error_text}")

        text_parts = [
            item.text for item in result.content if hasattr(item, "text") and item.text
        ]

        if text_parts:
            return "\n".join(text_parts)

        return str(result)

    return execute


def convert_mcp_tool(client: Any, mcp_tool: Any) -> StructuredTool:
    """Convert one MCP tool into a LangChain StructuredTool."""
    tool_name = mcp_tool.name
    tool_description = mcp_tool.description or f"Execute MCP tool {tool_name}"

    input_schema = get_input_schema(mcp_tool)
    properties = input_schema.get("properties", {})
    required = set(input_schema.get("required", []))

    fields = {}

    for arg_name, arg_info in properties.items():
        arg_type = python_type(arg_info.get("type"))
        description = arg_info.get("description", "")

        if arg_name in required:
            fields[arg_name] = (
                arg_type,
                Field(..., description=description),
            )
        else:
            fields[arg_name] = (
                arg_type,
                Field(default=None, description=description),
            )

    args_schema = create_model(
        f"{tool_name.title().replace('_', '')}Args",
        **fields,
    )

    return StructuredTool(
        name=tool_name,
        description=tool_description,
        args_schema=args_schema,
        coroutine=make_tool_func(client=client, tool_name=tool_name),
    )


async def main():
    if not os.getenv("OPENAI_API_KEY"):
        raise RuntimeError("Set OPENAI_API_KEY in your .env file.")

    mcp_url = "http://127.0.0.1:8000/mcp"

    mcp_token = os.getenv("MCP_BEARER_TOKEN")

    if not mcp_token:
        raise RuntimeError("MCP_BEARER_TOKEN is missing from .env")

    headers = {"Authorization": f"Bearer {mcp_token}"}

    # Create authenticated HTTP client
    async with httpx.AsyncClient(
        headers=headers,
        timeout=httpx.Timeout(30.0, read=300.0),
    ) as http_client:

        # Establish MCP Streamable HTTP transport
        async with streamable_http_client(
            mcp_url,
            http_client=http_client,
        ) as (read_stream, write_stream, get_session_id):

            # Create MCP session
            async with ClientSession(
                read_stream,
                write_stream,
            ) as session:

                await session.initialize()

                print("MCP session initialized successfully.")

                # Discover MCP tools
                response = await session.list_tools()
                mcp_tools = response.tools

                print("\nAvailable MCP tools:")

                for tool in mcp_tools:
                    print("-", tool.name)

                # Convert MCP tools into LangChain tools
                langchain_tools = [
                    convert_mcp_tool(session, tool) for tool in mcp_tools
                ]

                # Configure LLM
                model = ChatOpenAI(
                    model="gpt-4o-mini",
                    temperature=0,
                )

                # Create LangChain agent
                agent = create_agent(
                    model,
                    langchain_tools,
                )

                questions = [
                    "List the employees in Engineering.",
                    "Find all unpaid invoices for customers in Hyderabad.",
                    "Calculate the outstanding amount for each customer.",
                ]

                for question in questions:

                    print(f"\nUSER: {question}")

                    try:
                        response = await agent.ainvoke(
                            {
                                "messages": [
                                    {
                                        "role": "user",
                                        "content": question,
                                    }
                                ]
                            }
                        )

                        final_message = response["messages"][-1]

                        print("\nASSISTANT:", final_message.content)

                    except Exception as exc:
                        print(
                            f"\nERROR while answering '{question}': "
                            f"{type(exc).__name__}: {exc}"
                        )


if __name__ == "__main__":
    asyncio.run(main())
