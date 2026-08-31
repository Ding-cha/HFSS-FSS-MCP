"""Live FSS/metasurface feature test through the stdio MCP protocol."""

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
OUTPUT = ROOT / "test_output" / "fss_feature_test.aedt"


def is_error(result: Any) -> bool:
    return bool(getattr(result, "is_error", getattr(result, "isError", False)))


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


async def call(session, name: str, arguments=None, timeout=180):
    started = time.perf_counter()
    result = await session.call_tool(name, arguments or {}, read_timeout_seconds=timeout)
    elapsed = time.perf_counter() - started
    if is_error(result):
        raise RuntimeError(f"{name} failed after {elapsed:.1f}s: {result}")
    print(f"PASS {name:<34} {elapsed:6.1f}s", flush=True)
    return payload(result)


async def verify() -> None:
    OUTPUT.parent.mkdir(parents=True, exist_ok=True)
    params = StdioServerParameters(
        command=config.PYTHON_EXECUTABLE,
        args=[str(ROOT / "server.py")],
        cwd=ROOT,
    )
    async with stdio_client(params) as (read_stream, write_stream):
        async with ClientSession(read_stream, write_stream) as session:
            await session.initialize()
            tools = await session.list_tools()
            names = {tool.name for tool in tools.tools}
            required = {
                "hfss_create_fss_unit_cell",
                "hfss_create_rectangle",
                "hfss_rotate",
                "hfss_mirror",
                "hfss_rectangular_array",
                "hfss_duplicate_circular",
                "hfss_setup_fss_boundaries",
            }
            if missing := required - names:
                raise AssertionError(f"Missing FSS tools: {sorted(missing)}")
            print(f"PASS MCP exposes {len(names)} tools", flush=True)

            launched = False
            try:
                await call(session, "hfss_launch", {"non_graphical": True, "new_desktop": True}, 300)
                launched = True

                cell = await call(
                    session,
                    "hfss_create_fss_unit_cell",
                    {
                        "period_x": "10mm",
                        "period_y": "10mm",
                        "z_min": "-5mm",
                        "z_max": "5mm",
                        "name": "FSS_UnitCell",
                    },
                )
                if len(cell.get("faces", [])) != 6:
                    raise AssertionError(f"Expected six unit-cell faces: {cell}")

                await call(
                    session,
                    "hfss_create_rectangle",
                    {
                        "plane": "XY",
                        "origin": ["-2.5mm", "-2mm", "0mm"],
                        "sizes": ["5mm", "4mm"],
                        "name": "FSS_Patch",
                        "material": "copper",
                    },
                )
                await call(session, "hfss_assign_perfect_e", {"objects": ["FSS_Patch"], "name": "PEC_Patch"})
                await call(
                    session,
                    "hfss_rotate",
                    {"objects": ["FSS_Patch"], "axis": "Z", "angle": 30, "center": [0, 0, 0]},
                )
                mirrored = await call(
                    session,
                    "hfss_mirror",
                    {
                        "objects": ["FSS_Patch"],
                        "plane_origin": [0, 0, 0],
                        "plane_normal": [1, 0, 0],
                        "duplicate": True,
                    },
                )
                if not mirrored.get("created_objects"):
                    raise AssertionError(f"Mirror duplication created no object: {mirrored}")

                await call(
                    session,
                    "hfss_create_circle",
                    {
                        "plane": "XY",
                        "origin": ["-1mm", "-1mm", "1mm"],
                        "radius": "0.35mm",
                        "name": "ArraySeed",
                        "material": "copper",
                    },
                )
                array = await call(
                    session,
                    "hfss_rectangular_array",
                    {
                        "objects": ["ArraySeed"],
                        "u_vector": ["2mm", 0, 0],
                        "u_count": 2,
                        "v_vector": [0, "2mm", 0],
                        "v_count": 2,
                    },
                )
                if len(array.get("created_objects", [])) < 3:
                    raise AssertionError(f"2x2 rectangular array is incomplete: {array}")

                await call(
                    session,
                    "hfss_create_rectangle",
                    {
                        "plane": "XY",
                        "origin": ["2mm", "-0.25mm", "2mm"],
                        "sizes": ["1mm", "0.5mm"],
                        "name": "CircularSeed",
                        "material": "copper",
                    },
                )
                circular = await call(
                    session,
                    "hfss_duplicate_circular",
                    {"objects": ["CircularSeed"], "axis": "Z", "angle": 90, "count": 4},
                )
                if len(circular.get("created_objects", [])) < 3:
                    raise AssertionError(f"Four-element circular array is incomplete: {circular}")

                boundary_result = await call(
                    session,
                    "hfss_setup_fss_boundaries",
                    {
                        "cell_object": "FSS_UnitCell",
                        "propagation_axis": "Z",
                        "floquet_modes": 2,
                    },
                    240,
                )
                if len(boundary_result.get("periodic_boundaries", [])) != 2:
                    raise AssertionError(f"Expected two lattice pairs: {boundary_result}")
                if len(boundary_result.get("floquet_ports", [])) != 2:
                    raise AssertionError(f"Expected two Floquet ports: {boundary_result}")

                boundaries = await call(session, "hfss_list_boundaries")
                boundary_names = {item.get("name") for item in boundaries}
                if not {"PEC_Patch", "Floquet_Bottom", "Floquet_Top"}.issubset(boundary_names):
                    raise AssertionError(f"Boundary list is incomplete: {boundaries}")
                await call(
                    session,
                    "hfss_create_setup",
                    {"name": "Setup1", "frequency": "10GHz", "max_passes": 6, "max_delta_s": 0.02},
                )
                await call(
                    session,
                    "hfss_create_frequency_sweep",
                    {
                        "setup_name": "Setup1",
                        "start_frequency": 6.0,
                        "stop_frequency": 14.0,
                        "points": 81,
                        "unit": "GHz",
                        "name": "Sweep1",
                        "sweep_type": "Interpolating",
                    },
                )

                objects = await call(session, "hfss_list_objects")
                if len(objects) < 10:
                    raise AssertionError(f"Expected array objects in model: {objects}")
                await call(session, "hfss_get_object_info", {"object_name": "FSS_UnitCell"})
                await call(session, "hfss_save_project", {"file_path": str(OUTPUT)}, 180)
            finally:
                if launched:
                    await call(session, "hfss_close", {"save": True, "close_desktop": True}, 180)

    if not OUTPUT.is_file():
        raise AssertionError(f"FSS test project was not saved: {OUTPUT}")
    print(f"PASS FSS test project saved: {OUTPUT}", flush=True)


if __name__ == "__main__":
    sys.exit(asyncio.run(verify()) or 0)
