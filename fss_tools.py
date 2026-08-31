"""MCP tool registration for FSS, metasurface, periodic, and array workflows."""

from __future__ import annotations

from typing import Any


def register_fss_tools(mcp: Any, worker: Any) -> None:
    """Register FSS tools on an MCPServer/FastMCP-compatible application."""

    @mcp.tool()
    def hfss_list_objects(name_filter: str = "") -> list[dict[str, Any]]:
        """List model objects, materials, types, and bounding boxes."""
        return worker.call("fss_list_objects", name_filter)

    @mcp.tool()
    def hfss_get_object_info(object_name: str) -> dict[str, Any]:
        """Return object geometry including face IDs, centers, normals, and areas."""
        return worker.call("fss_object_info", object_name)

    @mcp.tool()
    def hfss_create_box(origin: list[Any], sizes: list[Any], name: str = "", material: str = "vacuum") -> dict[str, Any]:
        """Create a box from its lower-corner origin and XYZ sizes."""
        return worker.call("fss_create_box", origin, sizes, name, material)

    @mcp.tool()
    def hfss_create_cylinder(axis: str, origin: list[Any], radius: Any, height: Any, name: str = "", material: str = "vacuum", sides: int = 0) -> dict[str, Any]:
        """Create a cylinder along X, Y, or Z."""
        return worker.call("fss_create_cylinder", axis, origin, radius, height, name, material, sides)

    @mcp.tool()
    def hfss_create_rectangle(plane: str, origin: list[Any], sizes: list[Any], name: str = "", material: str = "vacuum") -> dict[str, Any]:
        """Create a covered rectangular sheet on XY, YZ, or ZX/XZ."""
        return worker.call("fss_create_rectangle", plane, origin, sizes, name, material)

    @mcp.tool()
    def hfss_create_circle(plane: str, origin: list[Any], radius: Any, name: str = "", material: str = "vacuum", sides: int = 0) -> dict[str, Any]:
        """Create a covered circular sheet for disks, rings, and resonator patterns."""
        return worker.call("fss_create_circle", plane, origin, radius, name, material, sides)

    @mcp.tool()
    def hfss_create_fss_unit_cell(period_x: Any, period_y: Any, z_min: Any, z_max: Any, name: str = "FSS_UnitCell", material: str = "vacuum") -> dict[str, Any]:
        """Create an XY-centered FSS unit-cell volume spanning z_min to z_max."""
        return worker.call("fss_create_unit_cell", period_x, period_y, z_min, z_max, name, material)

    @mcp.tool()
    def hfss_unite(objects: list[str], keep_originals: bool = False) -> dict[str, Any]:
        """Boolean-unite two or more geometry objects."""
        return worker.call("fss_unite", objects, keep_originals)

    @mcp.tool()
    def hfss_subtract(blank_objects: list[str], tool_objects: list[str], keep_originals: bool = False) -> dict[str, Any]:
        """Subtract tool objects from blank objects, useful for slots and rings."""
        return worker.call("fss_subtract", blank_objects, tool_objects, keep_originals)

    @mcp.tool()
    def hfss_move(objects: list[str], vector: list[Any]) -> dict[str, Any]:
        """Translate geometry objects by an XYZ vector."""
        return worker.call("fss_move", objects, vector)

    @mcp.tool()
    def hfss_rotate(objects: list[str], axis: str, angle: Any, center: list[Any] | None = None) -> dict[str, Any]:
        """Rotate objects around an X/Y/Z axis through an optional center point."""
        return worker.call("fss_rotate", objects, axis, angle, center)

    @mcp.tool()
    def hfss_mirror(objects: list[str], plane_origin: list[Any], plane_normal: list[Any], duplicate: bool = False, duplicate_assignments: bool = True) -> dict[str, Any]:
        """Mirror objects across an arbitrary plane, optionally keeping mirrored copies."""
        return worker.call("fss_mirror", objects, plane_origin, plane_normal, duplicate, duplicate_assignments)

    @mcp.tool()
    def hfss_duplicate_linear(objects: list[str], vector: list[Any], count: int, duplicate_assignments: bool = True) -> dict[str, Any]:
        """Create a linear array; count includes the original element."""
        return worker.call("fss_duplicate_linear", objects, vector, count, duplicate_assignments)

    @mcp.tool()
    def hfss_duplicate_circular(objects: list[str], axis: str, angle: Any, count: int, duplicate_assignments: bool = True) -> dict[str, Any]:
        """Create a circular array around a global X/Y/Z axis; count includes the original."""
        return worker.call("fss_duplicate_circular", objects, axis, angle, count, duplicate_assignments)

    @mcp.tool()
    def hfss_rectangular_array(objects: list[str], u_vector: list[Any], u_count: int, v_vector: list[Any], v_count: int, duplicate_assignments: bool = True) -> dict[str, Any]:
        """Create a finite two-direction FSS/metasurface array; counts include originals."""
        return worker.call("fss_rectangular_array", objects, u_vector, u_count, v_vector, v_count, duplicate_assignments)

    @mcp.tool()
    def hfss_assign_perfect_e(objects: list[str], name: str = "") -> dict[str, Any]:
        """Assign an ideal PEC boundary to one or more pattern sheets."""
        return worker.call("fss_assign_perfect_e", objects, name)

    @mcp.tool()
    def hfss_assign_finite_conductivity(objects: list[str], conductivity: float = 58000000, thickness: Any = "0.035mm", name: str = "", two_sided: bool = True) -> dict[str, Any]:
        """Assign finite sheet conductivity for copper or other metasurface conductors."""
        return worker.call("fss_assign_finite_conductivity", objects, conductivity, thickness, name, two_sided)

    @mcp.tool()
    def hfss_assign_impedance_sheet(objects: list[str], resistance: float = 50.0, reactance: float = 0.0, name: str = "") -> dict[str, Any]:
        """Assign a surface impedance boundary to metasurface sheets."""
        return worker.call("fss_assign_impedance", objects, resistance, reactance, name)

    @mcp.tool()
    def hfss_list_boundaries(name_filter: str = "") -> list[dict[str, Any]]:
        """List periodic boundaries, conductor boundaries, and Floquet ports with properties."""
        return worker.call("fss_list_boundaries", name_filter)

    @mcp.tool()
    def hfss_create_setup(name: str = "Setup1", frequency: Any = "10GHz", max_passes: int = 10, min_passes: int = 1, max_delta_s: float = 0.02) -> dict[str, Any]:
        """Create an HFSS adaptive solution setup for an FSS/metasurface model."""
        return worker.call("fss_create_setup", name, frequency, max_passes, min_passes, max_delta_s)

    @mcp.tool()
    def hfss_create_frequency_sweep(setup_name: str, start_frequency: float, stop_frequency: float, points: int = 201, unit: str = "GHz", name: str = "Sweep1", sweep_type: str = "Interpolating", save_fields: bool = False) -> dict[str, Any]:
        """Create a linear-count frequency sweep under an existing setup."""
        return worker.call("fss_create_frequency_sweep", setup_name, start_frequency, stop_frequency, points, unit, name, sweep_type, save_fields)

    @mcp.tool()
    def hfss_assign_lattice_pair(face_a: int, face_b: int, reverse_v: bool = False, phase_delay: str = "UseScanAngle", phase_param1: Any = "0deg", phase_param2: Any = "0deg", name: str = "") -> dict[str, Any]:
        """Assign a periodic lattice pair with scan-angle, scan-UV, or explicit phase control."""
        return worker.call("fss_assign_lattice_pair", face_a, face_b, reverse_v, phase_delay, phase_param1, phase_param2, name)

    @mcp.tool()
    def hfss_auto_assign_lattice_pairs(object_name: str, coordinate_plane: str = "XY", coordinate_system: str = "Global") -> dict[str, Any]:
        """Automatically assign both periodic side-wall pairs to a unit-cell object."""
        return worker.call("fss_auto_lattice_pairs", object_name, coordinate_plane, coordinate_system)

    @mcp.tool()
    def hfss_create_floquet_port(assignment: int | str, modes: int = 2, name: str = "", lattice_origin: list[Any] | None = None, lattice_a_end: list[Any] | None = None, lattice_b_end: list[Any] | None = None, renormalize: bool = True, deembed_distance: Any = 0, reporter_filter: bool | list[bool] = True) -> dict[str, Any]:
        """Create a Floquet port with automatic or explicit lattice A/B vectors."""
        return worker.call("fss_create_floquet_port", assignment, modes, name, lattice_origin, lattice_a_end, lattice_b_end, renormalize, deembed_distance, reporter_filter)

    @mcp.tool()
    def hfss_setup_fss_boundaries(cell_object: str, propagation_axis: str = "Z", floquet_modes: int = 2, lower_port_name: str = "Floquet_Bottom", upper_port_name: str = "Floquet_Top", deembed_distance: Any = 0) -> dict[str, Any]:
        """Automatically add two periodic pairs and two Floquet ports to a box-like unit cell."""
        return worker.call("fss_setup_boundaries", cell_object, propagation_axis, floquet_modes, lower_port_name, upper_port_name, deembed_distance)
