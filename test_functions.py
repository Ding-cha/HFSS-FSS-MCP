"""End-to-end functional test for the HFSS MCP tools."""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

import config


ROOT = Path(__file__).resolve().parent
OUTPUT_DIR = ROOT / "test_output"
PROJECT_FILE = OUTPUT_DIR / "mcp_function_test.aedt"


def is_error(result: Any) -> bool:
    return bool(getattr(result, "is_error", getattr(result, "isError", False)))


def payload(result: Any) -> Any:
    structured = getattr(result, "structured_content", None)
    if structured is None:
        structured = getattr(result, "structuredContent", None)
    if structured is not None:
        return structured
    for item in getattr(result, "content", []):
        text = getattr(item, "text", None)
        if text:
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return text
    return None


async def call(
    session: ClientSession,
    name: str,
    arguments: dict[str, Any] | None = None,
    timeout: float = 120,
) -> Any:
    started = time.perf_counter()
    result = await session.call_tool(
        name,
        arguments or {},
        read_timeout_seconds=timeout,
    )
    elapsed = time.perf_counter() - started
    if is_error(result):
        raise RuntimeError(f"{name} failed after {elapsed:.1f}s: {result}")
    print(f"PASS {name:<28} {elapsed:6.1f}s")
    return payload(result)


async def verify() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    server_file = ROOT / "server.py"
    params = StdioServerParameters(
        command=config.PYTHON_EXECUTABLE,
        args=[str(server_file)],
        cwd=ROOT,
    )

    expected_tools = {
        "hfss_status",
        "hfss_launch",
        "hfss_connect",
        "hfss_project_info",
        "hfss_activate_design",
        "hfss_get_variables",
        "hfss_set_variable",
        "hfss_analyze",
        "hfss_get_solution_data",
        "hfss_export_touchstone",
        "hfss_save_project",
        "hfss_close",
    }

    async with stdio_client(params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            started = time.perf_counter()
            await session.initialize()
            listed = await session.list_tools()
            names = {tool.name for tool in listed.tools}
            missing = expected_tools - names
            if missing:
                raise AssertionError(f"Missing MCP tools: {sorted(missing)}")
            print(f"PASS MCP initialize/list_tools       {time.perf_counter() - started:6.1f}s")

            status = await call(session, "hfss_status", timeout=30)
            if status.get("configured_hfss_version") != "2023.1":
                raise AssertionError(f"Unexpected configured version: {status}")

            launched = False
            try:
                info = await call(
                    session,
                    "hfss_launch",
                    {"non_graphical": True, "new_desktop": True},
                    timeout=300,
                )
                launched = True
                design_name = info.get("design_name")
                if not design_name:
                    raise AssertionError(f"HFSS did not create an active design: {info}")

                project_info = await call(session, "hfss_project_info", timeout=60)
                if design_name not in project_info.get("designs", []):
                    raise AssertionError(f"Active design not present in design list: {project_info}")

                await call(
                    session,
                    "hfss_activate_design",
                    {"design_name": design_name},
                    timeout=60,
                )

                await call(
                    session,
                    "hfss_set_variable",
                    {
                        "name": "mcp_test_width",
                        "expression": "2.5mm",
                        "scope": "design",
                        "sweep": True,
                    },
                    timeout=60,
                )
                variables = await call(
                    session,
                    "hfss_get_variables",
                    {"scope": "design"},
                    timeout=60,
                )
                if variables.get("mcp_test_width") != "2.5mm":
                    raise AssertionError(f"Variable round-trip failed: {variables}")

                await call(
                    session,
                    "hfss_save_project",
                    {"file_path": str(PROJECT_FILE)},
                    timeout=120,
                )
                if not PROJECT_FILE.is_file():
                    raise AssertionError(f"Saved project was not created: {PROJECT_FILE}")
            finally:
                if launched:
                    await call(
                        session,
                        "hfss_close",
                        {"save": True, "close_desktop": True},
                        timeout=180,
                    )

    # Reopen using a fresh MCP server process to validate persistence and cleanup.
    async with stdio_client(params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            reopened = False
            try:
                await call(
                    session,
                    "hfss_launch",
                    {
                        "project_path": str(PROJECT_FILE),
                        "non_graphical": True,
                        "new_desktop": True,
                    },
                    timeout=300,
                )
                reopened = True
                variables = await call(
                    session,
                    "hfss_get_variables",
                    {"scope": "design"},
                    timeout=60,
                )
                if variables.get("mcp_test_width") != "2.5mm":
                    raise AssertionError(f"Saved variable was not restored: {variables}")
            finally:
                if reopened:
                    await call(
                        session,
                        "hfss_close",
                        {"save": False, "close_desktop": True},
                        timeout=180,
                    )

    print(f"PASS project persistence          {PROJECT_FILE}")
    print("SKIP hfss_analyze: blank test project has no valid setup/geometry")
    print("SKIP hfss_get_solution_data: no solved setup")
    print("SKIP hfss_export_touchstone: no solved S-parameter data")


if __name__ == "__main__":
    sys.exit(asyncio.run(verify()) or 0)

