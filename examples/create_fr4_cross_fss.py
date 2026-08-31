"""Build and validate a parameterized FR4 cross-element FSS through MCP."""

from __future__ import annotations

import asyncio
import json
import sys
import time
from pathlib import Path
from typing import Any


ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from mcp import ClientSession, StdioServerParameters
from mcp.client.stdio import stdio_client

import config


OUTPUT = ROOT / "test_output" / "fr4_cross_fss.aedt"


def payload(result: Any) -> Any:
    structured = getattr(result, "structured_content", None)
    if structured is None:
        structured = getattr(result, "structuredContent", None)
    if structured is not None:
        if isinstance(structured, dict) and set(structured) == {"result"}:
            return structured["result"]
        return structured
    for item in getattr(result, "content", []):
        text = getattr(item, "text", None)
        if text:
            try:
                return json.loads(text)
            except json.JSONDecodeError:
                return text
    return None


async def call(session: ClientSession, name: str, arguments: dict[str, Any] | None = None, timeout: int = 240):
    started = time.perf_counter()
    result = await session.call_tool(name, arguments or {}, read_timeout_seconds=timeout)
    elapsed = time.perf_counter() - started
    if bool(getattr(result, "is_error", getattr(result, "isError", False))):
        raise RuntimeError(f"{name} failed after {elapsed:.1f}s: {result}")
    print(f"PASS {name:<34} {elapsed:6.1f}s", flush=True)
    return payload(result)


async def build() -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    params = StdioServerParameters(
        command=config.PYTHON_EXECUTABLE,
        args=[str(ROOT / "server.py")],
        cwd=ROOT,
    )

    async with stdio_client(params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            launched = False
            try:
                await call(
                    session,
                    "hfss_launch",
                    {"non_graphical": False, "new_desktop": True},
                    300,
                )
                launched = True

                variables = {
                    "period_x": "10mm",
                    "period_y": "10mm",
                    "substrate_thickness": "1.6mm",
                    "arm_length": "7mm",
                    "arm_width": "1mm",
                    "copper_thickness": "0.035mm",
                }
                for name, expression in variables.items():
                    await call(
                        session,
                        "hfss_set_variable",
                        {"name": name, "expression": expression, "scope": "design", "sweep": True},
                    )

                await call(
                    session,
                    "hfss_create_fss_unit_cell",
                    {
                        "period_x": "period_x",
                        "period_y": "period_y",
                        "z_min": "-5mm",
                        "z_max": "5mm",
                        "name": "FSS_Air_Cell",
                        "material": "vacuum",
                    },
                )
                substrate = await call(
                    session,
                    "hfss_create_box",
                    {
                        "origin": ["-period_x/2", "-period_y/2", "-substrate_thickness"],
                        "sizes": ["period_x", "period_y", "substrate_thickness"],
                        "name": "FR4_Substrate",
                        "material": "FR4_epoxy",
                    },
                )
                if "fr4" not in str(substrate.get("material", "")).lower():
                    raise AssertionError(f"Unexpected substrate material: {substrate}")

                await call(
                    session,
                    "hfss_create_rectangle",
                    {
                        "plane": "XY",
                        "origin": ["-arm_length/2", "-arm_width/2", "0mm"],
                        "sizes": ["arm_length", "arm_width"],
                        "name": "Cross_Horizontal",
                        "material": "copper",
                    },
                )
                await call(
                    session,
                    "hfss_create_rectangle",
                    {
                        "plane": "XY",
                        "origin": ["-arm_width/2", "-arm_length/2", "0mm"],
                        "sizes": ["arm_width", "arm_length"],
                        "name": "Cross_Vertical",
                        "material": "copper",
                    },
                )
                await call(
                    session,
                    "hfss_unite",
                    {"objects": ["Cross_Horizontal", "Cross_Vertical"], "keep_originals": False},
                )
                await call(
                    session,
                    "hfss_assign_finite_conductivity",
                    {
                        "objects": ["Cross_Horizontal"],
                        "conductivity": 58000000,
                        "thickness": "copper_thickness",
                        "name": "Copper_Cross",
                        "two_sided": True,
                    },
                )

                boundaries = await call(
                    session,
                    "hfss_setup_fss_boundaries",
                    {
                        "cell_object": "FSS_Air_Cell",
                        "propagation_axis": "Z",
                        "floquet_modes": 2,
                        "lower_port_name": "Floquet_Bottom",
                        "upper_port_name": "Floquet_Top",
                    },
                )
                if len(boundaries.get("periodic_boundaries", [])) != 2:
                    raise AssertionError(f"Expected two periodic pairs: {boundaries}")
                if len(boundaries.get("floquet_ports", [])) != 2:
                    raise AssertionError(f"Expected two Floquet ports: {boundaries}")

                await call(
                    session,
                    "hfss_create_setup",
                    {
                        "name": "Setup1",
                        "frequency": "10GHz",
                        "max_passes": 8,
                        "min_passes": 1,
                        "max_delta_s": 0.02,
                    },
                )
                await call(
                    session,
                    "hfss_create_frequency_sweep",
                    {
                        "setup_name": "Setup1",
                        "start_frequency": 6.0,
                        "stop_frequency": 14.0,
                        "points": 161,
                        "unit": "GHz",
                        "name": "Sweep1",
                        "sweep_type": "Interpolating",
                    },
                )

                objects = await call(session, "hfss_list_objects")
                object_names = {item.get("name") for item in objects}
                expected = {"FSS_Air_Cell", "FR4_Substrate", "Cross_Horizontal"}
                if not expected.issubset(object_names):
                    raise AssertionError(f"Model objects are incomplete: {objects}")

                boundary_list = await call(session, "hfss_list_boundaries")
                boundary_names = {item.get("name") for item in boundary_list}
                if not {"Copper_Cross", "Floquet_Bottom", "Floquet_Top"}.issubset(boundary_names):
                    raise AssertionError(f"Model boundaries are incomplete: {boundary_list}")

                await call(session, "hfss_save_project", {"file_path": str(OUTPUT)}, 180)
                info = await call(session, "hfss_project_info")
                print(json.dumps(info, ensure_ascii=False, indent=2), flush=True)
            finally:
                if launched:
                    await call(
                        session,
                        "hfss_close",
                        {"save": True, "close_desktop": True},
                        240,
                    )

    if not OUTPUT.is_file():
        raise AssertionError(f"Project was not saved: {OUTPUT}")
    print(f"PASS FR4 cross FSS project saved: {OUTPUT}", flush=True)


if __name__ == "__main__":
    sys.exit(asyncio.run(build()) or 0)
