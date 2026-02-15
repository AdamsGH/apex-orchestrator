"""API routes for MCP (Model Context Protocol) tools."""
from __future__ import annotations

import logging
from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel

from big_brain.context.mcp_client import MCPClient
from big_brain.config import config

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/mcp", tags=["mcp"])

# Singleton MCP client
_mcp_client: MCPClient | None = None


def get_mcp_client() -> MCPClient:
    """Get or create MCP client singleton."""
    global _mcp_client
    if _mcp_client is None:
        mcp_url = config.mcp_server_url or "http://localhost:3000"
        _mcp_client = MCPClient(url=mcp_url)
    return _mcp_client


class ToolCallRequest(BaseModel):
    """Request to call an MCP tool."""
    tool_name: str
    arguments: dict[str, Any]


@router.get("/tools")
async def list_tools():
    """List all available MCP tools.

    Returns:
        List of tool descriptors with name, description, and inputSchema
    """
    try:
        client = get_mcp_client()
        tools = await client.list_tools()
        return {"tools": tools}
    except Exception as e:
        logger.error(f"Failed to list MCP tools: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to list tools: {str(e)}")


@router.get("/tools/{tool_name}/schema")
async def get_tool_schema(tool_name: str):
    """Get input schema for a specific MCP tool.

    Args:
        tool_name: Name of the tool

    Returns:
        JSON Schema for the tool's input parameters
    """
    try:
        client = get_mcp_client()
        schema = await client.get_tool_schema(tool_name)

        if not schema:
            raise HTTPException(404, f"Tool not found: {tool_name}")

        return {"tool_name": tool_name, "schema": schema}
    except HTTPException:
        raise
    except Exception as e:
        logger.error(f"Failed to get schema for {tool_name}: {e}", exc_info=True)
        raise HTTPException(500, f"Failed to get tool schema: {str(e)}")


@router.post("/tools/call")
async def call_tool(request: ToolCallRequest):
    """Call an MCP tool with specified arguments.

    Args:
        request: Tool name and arguments

    Returns:
        Tool execution result
    """
    try:
        client = get_mcp_client()
        result = await client.call_tool(request.tool_name, **request.arguments)

        return {
            "tool_name": request.tool_name,
            "arguments": request.arguments,
            "result": result,
        }
    except Exception as e:
        logger.error(
            f"Failed to call tool {request.tool_name}: {e}",
            exc_info=True,
        )
        raise HTTPException(500, f"Failed to call tool: {str(e)}")


@router.get("/status")
async def mcp_status():
    """Get MCP server connection status.

    Returns:
        Connection status and server info
    """
    try:
        client = get_mcp_client()
        # Try to list tools to verify connection
        tools = await client.list_tools()

        return {
            "connected": True,
            "url": client.url,
            "session_id": client._session_id,
            "tools_count": len(tools),
        }
    except Exception as e:
        logger.warning(f"MCP status check failed: {e}")
        return {
            "connected": False,
            "url": _mcp_client.url if _mcp_client else config.mcp_server_url,
            "error": str(e),
        }
