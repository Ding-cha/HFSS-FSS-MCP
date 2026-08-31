"""Live end-to-end test: starts an empty HFSS session, then closes it."""

from __future__ import annotations

import asyncio
import sys
from pathlib import Path

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

import config


def is_error(result) -> bool:
    return bool(getattr(result, "is_error", getattr(result, "isError", False)))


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
            launched = await session.call_tool(
                "hfss_launch",
                {"non_graphical": True, "new_desktop": True},
                read_timeout_seconds=240,
            )
            if is_error(launched):
                raise RuntimeError(f"hfss_launch failed: {launched}")
            print("HFSS launch OK")
            try:
                info = await session.call_tool("hfss_project_info", {}, read_timeout_seconds=60)
                if is_error(info):
                    raise RuntimeError(f"hfss_project_info failed: {info}")
                print("HFSS project query OK")
            finally:
                closed = await session.call_tool(
                    "hfss_close",
                    {"save": False, "close_desktop": True},
                    read_timeout_seconds=120,
                )
                if is_error(closed):
                    raise RuntimeError(f"hfss_close failed: {closed}")
                print("HFSS close OK")


if __name__ == "__main__":
    sys.exit(asyncio.run(verify()) or 0)
