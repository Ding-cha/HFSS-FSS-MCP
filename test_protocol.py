"""End-to-end stdio MCP handshake test; does not launch HFSS."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

import config


async def verify() -> None:
    server_file = Path(__file__).with_name("server.py")
    params = StdioServerParameters(
        command=config.PYTHON_EXECUTABLE,
        args=[str(server_file)],
        cwd=server_file.parent,
    )
    async with stdio_client(params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            listed = await session.list_tools()
            names = [tool.name for tool in listed.tools]
            assert "hfss_status" in names
            result = await session.call_tool("hfss_status", {})
            assert not getattr(result, "is_error", getattr(result, "isError", False))
            print(f"MCP handshake OK; {len(names)} tools: {', '.join(names)}")


if __name__ == "__main__":
    sys.exit(asyncio.run(verify()) or 0)

