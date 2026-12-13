"""Run with Python and the MCP Python SDK 2.x installed."""
import asyncio
from http.client import HTTPConnection, HTTPException


def _probe():
    connection = HTTPConnection("127.0.0.1", 8000, timeout=1.0)
    try:
        connection.request("GET", "/health")
        with connection.getresponse() as response:
            return "ok" if 200 <= response.status < 300 else "unavailable"
    except (OSError, HTTPException):
        return "unavailable"
    finally:
        connection.close()


async def router_health() -> str:
    """Check local router health without exposing response content."""
    try:
        return await asyncio.wait_for(asyncio.to_thread(_probe), timeout=1.5)
    except asyncio.TimeoutError:
        return "unavailable"


def main():
    from mcp.server.mcpserver import MCPServer
    from mcp.types import ToolAnnotations

    server = MCPServer("router-health")
    server.tool(structured_output=False, annotations=ToolAnnotations(read_only_hint=True))(router_health)
    server.run(transport="stdio")


if __name__ == "__main__":
    main()
