"""MCP (Model Context Protocol) client — Streamable HTTP transport.

Speaks JSON-RPC 2.0 over HTTP POST /mcp, as required by the MCP SDK
StreamableHTTPServerTransport on the server side.
"""

import asyncio
import json
import logging
from typing import Any

import httpx

from big_brain.config import config


logger = logging.getLogger(__name__)

# MCP protocol version (Streamable HTTP)
MCP_PROTOCOL_VERSION = "2025-03-26"


class MCPClient:
    """Client for MCP server communication via Streamable HTTP transport.

    Handles session lifecycle (initialize → tools/list → tools/call)
    and reconnects automatically when the session expires.
    """

    def __init__(self, url: str = "http://localhost:3000") -> None:
        self.url = url.rstrip("/")
        self.mcp_endpoint = f"{self.url}/mcp"
        self.timeout = config.mcp.timeout
        self.max_retries = config.mcp.max_retries
        self.base_delay = 1.0
        self._session_id: str | None = None
        self._request_id = 0
        logger.info("Initialized MCP client with URL: %s", self.url)

    # -- low-level transport ------------------------------------------------

    def _next_id(self) -> int:
        self._request_id += 1
        return self._request_id

    async def _send_jsonrpc(
        self,
        method: str,
        params: dict[str, Any] | None = None,
        *,
        retry_count: int = 0,
    ) -> dict[str, Any]:
        """Send a JSON-RPC 2.0 request to POST /mcp.

        Returns the ``result`` field of the response (raises on error).
        """
        payload: dict[str, Any] = {
            "jsonrpc": "2.0",
            "method": method,
            "id": self._next_id(),
        }
        if params is not None:
            payload["params"] = params

        headers: dict[str, str] = {
            "Content-Type": "application/json",
            "Accept": "application/json, text/event-stream",
        }
        if self._session_id:
            headers["mcp-session-id"] = self._session_id

        try:
            async with httpx.AsyncClient(timeout=self.timeout) as client:
                response = await client.post(
                    self.mcp_endpoint, json=payload, headers=headers
                )
                response.raise_for_status()

                # Capture session id from first response
                if sid := response.headers.get("mcp-session-id"):
                    self._session_id = sid

                data = self._parse_response(response)

                # JSON-RPC error
                if "error" in data:
                    err = data["error"]
                    raise ValueError(
                        f"MCP error {err.get('code')}: {err.get('message')}"
                    )

                return data.get("result", {})

        except (httpx.HTTPError, asyncio.TimeoutError, ValueError) as exc:
            if retry_count < self.max_retries:
                delay = self.base_delay * (2 ** retry_count)
                logger.warning(
                    "MCP request %s failed (attempt %d/%d): %s. Retrying in %.1fs...",
                    method, retry_count + 1, self.max_retries, exc, delay,
                )
                await asyncio.sleep(delay)
                # If session expired, re-initialize
                if isinstance(exc, httpx.HTTPStatusError) and exc.response.status_code in (400, 404):
                    self._session_id = None
                    await self._ensure_session()
                return await self._send_jsonrpc(method, params, retry_count=retry_count + 1)

            logger.error("MCP request %s failed after %d retries: %s", method, self.max_retries, exc)
            if isinstance(exc, asyncio.TimeoutError):
                raise TimeoutError(f"MCP {method} timed out") from exc
            if isinstance(exc, ValueError):
                raise
            raise ConnectionError(f"MCP {method} failed: {exc}") from exc

    @staticmethod
    def _parse_response(response: httpx.Response) -> dict[str, Any]:
        """Parse JSON-RPC response from either JSON or SSE body."""
        content_type = response.headers.get("content-type", "")

        if "text/event-stream" in content_type:
            # SSE: extract JSON from "data:" lines
            for line in response.text.splitlines():
                if line.startswith("data: "):
                    return json.loads(line[6:])
                if line.startswith("data:"):
                    return json.loads(line[5:])
            raise ValueError("No data line found in SSE response")

        return response.json()

    # -- session lifecycle --------------------------------------------------

    async def _ensure_session(self) -> None:
        """Initialize MCP session if not already active."""
        if self._session_id:
            return

        logger.debug("Initializing MCP session...")
        result = await self._send_jsonrpc(
            "initialize",
            {
                "protocolVersion": MCP_PROTOCOL_VERSION,
                "capabilities": {},
                "clientInfo": {"name": "apex-orchestrator", "version": "1.0.0"},
            },
        )
        logger.info(
            "MCP session initialized: server=%s, version=%s",
            result.get("serverInfo", {}).get("name", "?"),
            result.get("protocolVersion", "?"),
        )

    # -- public API ---------------------------------------------------------

    async def list_tools(self) -> list[dict[str, Any]]:
        """List available MCP tools.

        Returns:
            List of tool descriptors (name, description, inputSchema).
            Empty list if MCP is unavailable.
        """
        logger.info("Fetching list of available MCP tools")
        try:
            await self._ensure_session()
            result = await self._send_jsonrpc("tools/list")
            tools = result.get("tools", [])
            logger.info("Found %d MCP tools", len(tools))
            return tools
        except (ConnectionError, TimeoutError, ValueError) as exc:
            logger.error("Failed to list tools: %s", exc)
            return []

    async def call_tool(self, tool_name: str, **kwargs: Any) -> dict[str, Any]:
        """Call an MCP tool by name.

        Args:
            tool_name: Registered tool name (e.g. ``get_db_model``)
            **kwargs: Tool arguments

        Returns:
            Parsed tool result as dict.  Empty dict on failure.
        """
        logger.info("Calling MCP tool: %s with params: %s", tool_name, kwargs)
        try:
            await self._ensure_session()
            result = await self._send_jsonrpc(
                "tools/call",
                {"name": tool_name, "arguments": kwargs},
            )

            # MCP returns content as list of {type, text} blocks
            content_blocks = result.get("content", [])
            if result.get("isError"):
                text = content_blocks[0]["text"] if content_blocks else "unknown error"
                logger.error("MCP tool %s returned error: %s", tool_name, text)
                return {}

            # Parse first text block as JSON if possible, otherwise return raw
            if content_blocks:
                text = content_blocks[0].get("text", "")
                try:
                    return json.loads(text)
                except (json.JSONDecodeError, TypeError):
                    return {"text": text}

            return {}

        except (ConnectionError, TimeoutError, ValueError) as exc:
            logger.error("Failed to call tool %s: %s", tool_name, exc)
            return {}

    async def get_tool_schema(self, tool_name: str) -> dict[str, Any]:
        """Get input schema for a specific tool.

        Fetches tool list and extracts the inputSchema for the named tool.

        Returns:
            JSON Schema dict, or empty dict if not found.
        """
        logger.info("Fetching schema for tool: %s", tool_name)
        try:
            tools = await self.list_tools()
            for tool in tools:
                if tool.get("name") == tool_name:
                    return tool.get("inputSchema", {})
            logger.warning("Tool %s not found in tool list", tool_name)
            return {}
        except (ConnectionError, TimeoutError, ValueError) as exc:
            logger.error("Failed to get schema for %s: %s", tool_name, exc)
            return {}

    async def close(self) -> None:
        """Close the MCP session."""
        if not self._session_id:
            return
        try:
            headers = {"mcp-session-id": self._session_id}
            async with httpx.AsyncClient(timeout=5.0) as client:
                await client.delete(self.mcp_endpoint, headers=headers)
            logger.info("MCP session closed")
        except Exception as exc:
            logger.debug("Error closing MCP session: %s", exc)
        finally:
            self._session_id = None
