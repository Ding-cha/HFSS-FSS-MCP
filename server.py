"""HFSS MCP server entry point (stdio transport)."""

from __future__ import annotations

import logging
from typing import Any

try:
    # MCP Python SDK 2.x (current stable API).
    from mcp.server.mcpserver import MCPServer as MCPApplication
except ImportError:
    # MCP Python SDK 1.x compatibility.
    from mcp.server.fastmcp import FastMCP as MCPApplication

from hfss_backend import HfssWorker
from fss_tools import register_fss_tools


logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s %(levelname)s %(name)s: %(message)s",
)

mcp = MCPApplication(
    "HFSS",
    instructions=(
        "Control a local Ansys HFSS/AEDT installation through PyAEDT. "
        "Call hfss_status first, then hfss_launch or hfss_connect before project operations."
    ),
)
worker = HfssWorker()
register_fss_tools(mcp, worker)


@mcp.tool()
def hfss_status() -> dict[str, Any]:
    """Show configured/detected HFSS versions and the current connection state."""
    return worker.call("status")


@mcp.tool()
def hfss_launch(
    project_path: str = "",
    design_name: str = "",
    non_graphical: bool | None = None,
    new_desktop: bool | None = None,
) -> dict[str, Any]:
    """Launch configured HFSS, optionally opening an existing .aedt project."""
    return worker.call(
        "launch",
        project_path,
        design_name,
        non_graphical=non_graphical,
        new_desktop=new_desktop,
    )


@mcp.tool()
def hfss_connect(project_name: str = "", design_name: str = "") -> dict[str, Any]:
    """Connect to a running AEDT session instead of starting a new desktop."""
    return worker.call("connect", project_name, design_name)


@mcp.tool()
def hfss_project_info() -> dict[str, Any]:
    """Return the active project, design, solution type, setups, and sweeps."""
    return worker.call("project_info")


@mcp.tool()
def hfss_activate_design(design_name: str) -> dict[str, Any]:
    """Activate a design in the current HFSS project."""
    return worker.call("activate_design", design_name)


@mcp.tool()
def hfss_get_variables(scope: str = "all") -> dict[str, str]:
    """Read design and/or project variables. Scope: all, project, or design."""
    return worker.call("get_variables", scope)


@mcp.tool()
def hfss_set_variable(
    name: str,
    expression: str,
    scope: str = "design",
    sweep: bool = True,
) -> dict[str, Any]:
    """Create or update an HFSS variable, for example width='2.4mm'."""
    return worker.call("set_variable", name, expression, scope, sweep)


@mcp.tool()
def hfss_analyze(
    setup: str = "",
    cores: int | None = None,
    tasks: int | None = None,
    gpus: int | None = None,
) -> dict[str, Any]:
    """Run a blocking HFSS solve for one setup or all setups."""
    return worker.call("analyze", setup, cores, tasks, gpus)


@mcp.tool()
def hfss_get_solution_data(
    expressions: list[str],
    setup_sweep_name: str = "",
    domain: str = "Sweep",
    variations: dict[str, list[str]] | None = None,
    primary_sweep_variable: str = "Freq",
    formula: str = "db20",
) -> dict[str, Any]:
    """Read solution curves. Formula examples: real, imag, mag, db10, db20, phasedeg."""
    return worker.call(
        "solution_data",
        expressions,
        setup_sweep_name,
        domain,
        variations,
        primary_sweep_variable,
        formula,
    )


@mcp.tool()
def hfss_export_touchstone(output_file: str, setup: str = "", sweep: str = "") -> dict[str, Any]:
    """Export S-parameter results to a Touchstone file."""
    return worker.call("export_touchstone", output_file, setup, sweep)


@mcp.tool()
def hfss_save_project(file_path: str = "") -> dict[str, Any]:
    """Save the current project, optionally to a new .aedt path."""
    return worker.call("save_project", file_path)


@mcp.tool()
def hfss_close(save: bool = True, close_desktop: bool = False) -> dict[str, Any]:
    """Close the active project and optionally close the entire AEDT desktop."""
    return worker.call("close", save, close_desktop)


if __name__ == "__main__":
    mcp.run(transport="stdio")



