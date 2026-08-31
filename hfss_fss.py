"""FSS, metasurface, periodic-boundary, and array extensions for HFSS MCP."""

from __future__ import annotations

from typing import Any


def _json(value: Any) -> Any:
    if value is None or isinstance(value, (str, int, float, bool)):
        return value
    if isinstance(value, dict):
        return {str(key): _json(item) for key, item in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json(item) for item in value]
    if hasattr(value, "tolist"):
        return _json(value.tolist())
    return str(value)


class FssMixin:
    """Methods mixed into HfssBackend; all calls run on its dedicated worker thread."""

    @staticmethod
    def _fss_vector(values: list[Any], label: str) -> list[Any]:
        if not isinstance(values, list) or len(values) != 3:
            raise ValueError(f"{label} must contain exactly three values [x, y, z].")
        return values

    def _fss_object(self, name: str) -> Any:
        app = self._require_app()
        obj = app.modeler.get_object_from_name(name)
        if not obj:
            raise ValueError(f"Object {name!r} was not found. Available: {list(app.modeler.object_names)}")
        return obj

    def _fss_objects(self, names: str | list[str]) -> list[str]:
        app = self._require_app()
        selected = [names] if isinstance(names, str) else list(names)
        if not selected:
            raise ValueError("At least one object name is required.")
        available = set(str(item) for item in app.modeler.object_names)
        missing = [name for name in selected if name not in available]
        if missing:
            raise ValueError(f"Objects not found: {missing}. Available: {sorted(available)}")
        return selected

    @staticmethod
    def _fss_names(result: Any) -> list[str]:
        if isinstance(result, tuple) and len(result) >= 2:
            result = result[1]
        if result in (True, False, None):
            return []
        if isinstance(result, (list, tuple, set)):
            return [str(getattr(item, "name", item)) for item in result]
        return [str(getattr(result, "name", result))]

    @staticmethod
    def _fss_failed(result: Any) -> bool:
        return result is False or (isinstance(result, tuple) and result and result[0] is False)

    @staticmethod
    def _fss_negate(value: Any) -> Any:
        return -value if isinstance(value, (int, float)) else f"-({value})"

    def fss_object_info(self, object_name: str) -> dict[str, Any]:
        obj = self._fss_object(object_name)
        faces = []
        for face in obj.faces:
            vertices = list(face.vertices)
            normal = face.normal if face.is_planar and len(vertices) >= 3 else None
            faces.append(
                {
                    "id": int(face.id),
                    "center": _json(face.center),
                    "normal": _json(normal),
                    "area": _json(face.area),
                    "is_planar": bool(face.is_planar),
                }
            )
        return {
            "name": str(obj.name),
            "id": int(obj.id),
            "object_type": str(obj.object_type),
            "material": str(obj.material_name),
            "bounding_box": _json(obj.bounding_box),
            "faces": faces,
        }

    def fss_list_objects(self, name_filter: str = "") -> list[dict[str, Any]]:
        app = self._require_app()
        names = [str(name) for name in app.modeler.object_names]
        if name_filter:
            names = [name for name in names if name_filter.lower() in name.lower()]
        return [
            {
                "name": name,
                "object_type": str(self._fss_object(name).object_type),
                "material": str(self._fss_object(name).material_name),
                "bounding_box": _json(self._fss_object(name).bounding_box),
            }
            for name in names
        ]

    def fss_create_box(self, origin, sizes, name="", material="vacuum") -> dict[str, Any]:
        app = self._require_app()
        obj = app.modeler.create_box(
            self._fss_vector(origin, "origin"),
            self._fss_vector(sizes, "sizes"),
            name=name or None,
            material=material or None,
        )
        if not obj:
            raise RuntimeError("HFSS failed to create the box.")
        return self.fss_object_info(obj.name)

    def fss_create_cylinder(self, axis, origin, radius, height, name="", material="vacuum", sides=0):
        app = self._require_app()
        axis = str(axis).upper()
        if axis not in {"X", "Y", "Z"}:
            raise ValueError("axis must be X, Y, or Z.")
        obj = app.modeler.create_cylinder(
            axis,
            self._fss_vector(origin, "origin"),
            radius,
            height,
            num_sides=max(0, int(sides)),
            name=name or None,
            material=material or None,
        )
        if not obj:
            raise RuntimeError("HFSS failed to create the cylinder.")
        return self.fss_object_info(obj.name)

    def fss_create_rectangle(self, plane, origin, sizes, name="", material="vacuum"):
        app = self._require_app()
        plane = str(plane).upper()
        if plane not in {"XY", "YZ", "ZX", "XZ"}:
            raise ValueError("plane must be XY, YZ, or ZX/XZ.")
        if not isinstance(sizes, list) or len(sizes) != 2:
            raise ValueError("sizes must contain exactly two values.")
        obj = app.modeler.create_rectangle(
            plane,
            self._fss_vector(origin, "origin"),
            sizes,
            name=name or None,
            material=material or None,
            is_covered=True,
        )
        if not obj:
            raise RuntimeError("HFSS failed to create the rectangle.")
        return self.fss_object_info(obj.name)

    def fss_create_circle(self, plane, origin, radius, name="", material="vacuum", sides=0):
        app = self._require_app()
        plane = str(plane).upper()
        if plane not in {"XY", "YZ", "ZX", "XZ"}:
            raise ValueError("plane must be XY, YZ, or ZX/XZ.")
        obj = app.modeler.create_circle(
            plane,
            self._fss_vector(origin, "origin"),
            radius,
            num_sides=max(0, int(sides)),
            is_covered=True,
            name=name or None,
            material=material or None,
        )
        if not obj:
            raise RuntimeError("HFSS failed to create the circle.")
        return self.fss_object_info(obj.name)

    def fss_create_unit_cell(self, period_x, period_y, z_min, z_max, name="FSS_UnitCell", material="vacuum"):
        return self.fss_create_box(
            [f"-({period_x})/2", f"-({period_y})/2", z_min],
            [period_x, period_y, f"({z_max})-({z_min})"],
            name,
            material,
        )

    def fss_unite(self, objects, keep_originals=False):
        app = self._require_app()
        selected = self._fss_objects(objects)
        if len(selected) < 2:
            raise ValueError("At least two objects are required for unite.")
        result = app.modeler.unite(selected, keep_originals=keep_originals)
        if self._fss_failed(result):
            raise RuntimeError("HFSS unite operation failed.")
        return {"ok": True, "source_objects": selected, "result": _json(result)}

    def fss_subtract(self, blank_objects, tool_objects, keep_originals=False):
        app = self._require_app()
        blanks = self._fss_objects(blank_objects)
        tools = self._fss_objects(tool_objects)
        result = app.modeler.subtract(blanks, tools, keep_originals=keep_originals)
        if self._fss_failed(result):
            raise RuntimeError("HFSS subtract operation failed.")
        return {"ok": True, "blank_objects": blanks, "tool_objects": tools, "result": _json(result)}

    def fss_move(self, objects, vector):
        app = self._require_app()
        selected = self._fss_objects(objects)
        if app.modeler.move(selected, self._fss_vector(vector, "vector")) is False:
            raise RuntimeError("HFSS move operation failed.")
        return {"ok": True, "objects": selected, "vector": vector}

    def fss_rotate(self, objects, axis, angle, center=None):
        app = self._require_app()
        selected = self._fss_objects(objects)
        axis = str(axis).upper()
        if axis not in {"X", "Y", "Z"}:
            raise ValueError("axis must be X, Y, or Z.")
        if center is not None:
            center = self._fss_vector(center, "center")
            app.modeler.move(selected, [self._fss_negate(value) for value in center])
        try:
            if app.modeler.rotate(selected, axis, angle=angle, units="deg") is False:
                raise RuntimeError("HFSS rotate operation failed.")
        finally:
            if center is not None:
                app.modeler.move(selected, center)
        return {"ok": True, "objects": selected, "axis": axis, "angle": angle, "center": center or [0, 0, 0]}

    def fss_mirror(self, objects, plane_origin, plane_normal, duplicate=False, duplicate_assignments=True):
        app = self._require_app()
        selected = self._fss_objects(objects)
        result = app.modeler.mirror(
            selected,
            self._fss_vector(plane_origin, "plane_origin"),
            self._fss_vector(plane_normal, "plane_normal"),
            duplicate=duplicate,
            duplicate_assignment=duplicate_assignments,
        )
        if self._fss_failed(result):
            raise RuntimeError("HFSS mirror operation failed.")
        return {"ok": True, "source_objects": selected, "created_objects": self._fss_names(result)}

    def fss_duplicate_linear(self, objects, vector, count, duplicate_assignments=True):
        app = self._require_app()
        selected = self._fss_objects(objects)
        count = int(count)
        if not 2 <= count <= 2500:
            raise ValueError("count must be between 2 and 2500, including the original.")
        result = app.modeler.duplicate_along_line(
            selected,
            self._fss_vector(vector, "vector"),
            clones=count,
            attach=False,
            duplicate_assignment=duplicate_assignments,
        )
        if self._fss_failed(result):
            raise RuntimeError("HFSS linear duplication failed.")
        return {"ok": True, "source_objects": selected, "created_objects": self._fss_names(result)}

    def fss_duplicate_circular(self, objects, axis, angle, count, duplicate_assignments=True):
        app = self._require_app()
        selected = self._fss_objects(objects)
        axis = str(axis).upper()
        count = int(count)
        if axis not in {"X", "Y", "Z"}:
            raise ValueError("axis must be X, Y, or Z.")
        if not 2 <= count <= 2500:
            raise ValueError("count must be between 2 and 2500, including the original.")
        result = app.modeler.duplicate_around_axis(
            selected,
            axis,
            angle=angle,
            clones=count,
            create_new_objects=True,
            duplicate_assignment=duplicate_assignments,
        )
        if self._fss_failed(result):
            raise RuntimeError("HFSS circular duplication failed.")
        return {"ok": True, "source_objects": selected, "created_objects": self._fss_names(result)}

    def fss_rectangular_array(self, objects, u_vector, u_count, v_vector, v_count, duplicate_assignments=True):
        app = self._require_app()
        selected = self._fss_objects(objects)
        u_count, v_count = int(u_count), int(v_count)
        if u_count < 1 or v_count < 1:
            raise ValueError("u_count and v_count must be positive.")
        if u_count * v_count * len(selected) > 2500:
            raise ValueError("The requested array exceeds the 2500-object safety limit.")
        row, created = list(selected), []
        if u_count > 1:
            result = app.modeler.duplicate_along_line(
                selected,
                self._fss_vector(u_vector, "u_vector"),
                clones=u_count,
                attach=False,
                duplicate_assignment=duplicate_assignments,
            )
            if self._fss_failed(result):
                raise RuntimeError("HFSS U-direction array duplication failed.")
            new_objects = self._fss_names(result)
            row.extend(new_objects)
            created.extend(new_objects)
        if v_count > 1:
            result = app.modeler.duplicate_along_line(
                row,
                self._fss_vector(v_vector, "v_vector"),
                clones=v_count,
                attach=False,
                duplicate_assignment=duplicate_assignments,
            )
            if self._fss_failed(result):
                raise RuntimeError("HFSS V-direction array duplication failed.")
            created.extend(self._fss_names(result))
        return {"ok": True, "source_objects": selected, "created_objects": created, "u_count": u_count, "v_count": v_count}

    def fss_assign_perfect_e(self, objects, name=""):
        app = self._require_app()
        selected = self._fss_objects(objects)
        boundary = app.assign_perfecte_to_sheets(selected, name=name or None)
        if not boundary:
            raise RuntimeError("HFSS failed to assign Perfect E.")
        return {"name": str(boundary.name), "type": "Perfect E", "objects": selected}

    def fss_assign_finite_conductivity(self, objects, conductivity=58000000, thickness="0.035mm", name="", two_sided=True):
        app = self._require_app()
        selected = self._fss_objects(objects)
        boundary = app.assign_finite_conductivity(
            selected,
            conductivity=conductivity,
            use_thickness=True,
            thickness=thickness,
            is_two_side=two_sided,
            name=name or None,
        )
        if not boundary:
            raise RuntimeError("HFSS failed to assign finite conductivity.")
        return {"name": str(boundary.name), "type": "Finite Conductivity", "objects": selected}

    def fss_assign_impedance(self, objects, resistance=50.0, reactance=0.0, name=""):
        app = self._require_app()
        selected = self._fss_objects(objects)
        boundary = app.assign_impedance_to_sheet(selected, name=name or None, resistance=resistance, reactance=reactance)
        if not boundary:
            raise RuntimeError("HFSS failed to assign the impedance sheet.")
        return {"name": str(boundary.name), "type": "Impedance", "objects": selected}

    def fss_list_boundaries(self, name_filter=""):
        app = self._require_app()
        output = []
        for boundary in getattr(app, "boundaries", []):
            name = str(getattr(boundary, "name", ""))
            if name_filter and name_filter.lower() not in name.lower():
                continue
            output.append(
                {
                    "name": name,
                    "type": str(getattr(boundary, "type", getattr(boundary, "boundary_type", ""))),
                    "properties": _json(getattr(boundary, "props", {})),
                }
            )
        return output

    def fss_create_setup(self, name="Setup1", frequency="10GHz", max_passes=10, min_passes=1, max_delta_s=0.02):
        app = self._require_app()
        if name in list(getattr(app, "setup_names", [])):
            raise ValueError(f"Setup {name!r} already exists.")
        setup = app.create_setup(name)
        if not setup:
            raise RuntimeError("HFSS failed to create the solution setup.")
        setup.props["Frequency"] = frequency
        setup.props["MaximumPasses"] = int(max_passes)
        setup.props["MinimumPasses"] = int(min_passes)
        setup.props["MaxDeltaS"] = float(max_delta_s)
        if setup.update() is False:
            raise RuntimeError("HFSS created the setup but failed to update its properties.")
        return {
            "name": str(setup.name),
            "frequency": frequency,
            "max_passes": int(max_passes),
            "min_passes": int(min_passes),
            "max_delta_s": float(max_delta_s),
        }

    def fss_create_frequency_sweep(self, setup_name, start_frequency, stop_frequency, points=201, unit="GHz", name="Sweep1", sweep_type="Interpolating", save_fields=False):
        app = self._require_app()
        if setup_name not in list(getattr(app, "setup_names", [])):
            raise ValueError(f"Setup {setup_name!r} was not found. Available: {list(getattr(app, 'setup_names', []))}")
        if int(points) < 2:
            raise ValueError("points must be at least 2.")
        if sweep_type not in {"Discrete", "Interpolating", "Fast"}:
            raise ValueError("sweep_type must be Discrete, Interpolating, or Fast.")
        sweep = app.create_linear_count_sweep(
            setup_name,
            unit,
            start_frequency,
            stop_frequency,
            num_of_freq_points=int(points),
            name=name,
            save_fields=save_fields,
            sweep_type=sweep_type,
        )
        if not sweep:
            raise RuntimeError("HFSS failed to create the frequency sweep.")
        return {
            "setup": setup_name,
            "name": str(getattr(sweep, "name", name)),
            "start_frequency": start_frequency,
            "stop_frequency": stop_frequency,
            "points": int(points),
            "unit": unit,
            "sweep_type": sweep_type,
        }

    def fss_assign_lattice_pair(self, face_a, face_b, reverse_v=False, phase_delay="UseScanAngle", phase_param1="0deg", phase_param2="0deg", name=""):
        app = self._require_app()
        if phase_delay not in {"UseScanAngle", "UseScanUV", "InputPhaseDelay"}:
            raise ValueError("phase_delay must be UseScanAngle, UseScanUV, or InputPhaseDelay.")
        boundary = app.assign_lattice_pair(
            [int(face_a), int(face_b)],
            reverse_v=reverse_v,
            phase_delay=phase_delay,
            phase_delay_param1=phase_param1,
            phase_delay_param2=phase_param2,
            name=name or None,
        )
        if not boundary:
            raise RuntimeError("HFSS failed to assign the lattice pair.")
        return {"name": str(boundary.name), "type": "Lattice Pair", "faces": [int(face_a), int(face_b)]}

    def fss_auto_lattice_pairs(self, object_name, coordinate_plane="XY", coordinate_system="Global"):
        app = self._require_app()
        self._fss_object(object_name)
        coordinate_plane = str(coordinate_plane).upper()
        if coordinate_plane not in {"XY", "XZ", "YZ"}:
            raise ValueError("coordinate_plane must be XY, XZ, or YZ.")
        names = app.auto_assign_lattice_pairs(object_name, coordinate_system=coordinate_system, coordinate_plane=coordinate_plane)
        if not names:
            raise RuntimeError("HFSS did not create any lattice pairs.")
        return {"object": object_name, "coordinate_plane": coordinate_plane, "boundaries": _json(names)}

    def fss_create_floquet_port(self, assignment, modes=2, name="", lattice_origin=None, lattice_a_end=None, lattice_b_end=None, renormalize=True, deembed_distance=0, reporter_filter=True):
        app = self._require_app()
        modes = int(modes)
        if not 1 <= modes <= 100:
            raise ValueError("modes must be between 1 and 100.")
        vectors = (lattice_origin, lattice_a_end, lattice_b_end)
        if any(item is not None for item in vectors) and not all(item is not None for item in vectors):
            raise ValueError("Provide all three lattice vectors or leave all empty for automatic detection.")
        for item, label in zip(vectors, ("lattice_origin", "lattice_a_end", "lattice_b_end")):
            if item is not None:
                self._fss_vector(item, label)
        boundary = app.create_floquet_port(
            assignment,
            lattice_origin=lattice_origin,
            lattice_a_end=lattice_a_end,
            lattice_b_end=lattice_b_end,
            modes=modes,
            name=name or None,
            renormalize=renormalize,
            deembed_distance=deembed_distance,
            reporter_filter=reporter_filter,
        )
        if not boundary:
            raise RuntimeError("HFSS failed to create the Floquet port.")
        return {"name": str(boundary.name), "type": "Floquet Port", "assignment": assignment, "modes": modes}

    def _fss_extreme_faces(self, object_name, axis):
        obj = self._fss_object(object_name)
        index = {"X": 0, "Y": 1, "Z": 2}[axis]
        lower, upper = float(obj.bounding_box[index]), float(obj.bounding_box[index + 3])
        tolerance = max(abs(upper - lower) * 1e-8, 1e-9)
        low = [face for face in obj.faces if abs(float(face.center[index]) - lower) <= tolerance]
        high = [face for face in obj.faces if abs(float(face.center[index]) - upper) <= tolerance]
        if not low or not high:
            raise RuntimeError(f"Could not identify {axis}-normal extreme faces of {object_name!r}.")
        return int(max(low, key=lambda face: float(face.area)).id), int(max(high, key=lambda face: float(face.area)).id)

    def fss_setup_boundaries(self, cell_object, propagation_axis="Z", floquet_modes=2, lower_port_name="Floquet_Bottom", upper_port_name="Floquet_Top", deembed_distance=0):
        axis = str(propagation_axis).upper()
        if axis not in {"X", "Y", "Z"}:
            raise ValueError("propagation_axis must be X, Y, or Z.")
        plane = {"X": "YZ", "Y": "XZ", "Z": "XY"}[axis]
        lattice = self.fss_auto_lattice_pairs(cell_object, plane)
        lower_face, upper_face = self._fss_extreme_faces(cell_object, axis)
        lower = self.fss_create_floquet_port(lower_face, floquet_modes, lower_port_name, deembed_distance=deembed_distance)
        upper = self.fss_create_floquet_port(upper_face, floquet_modes, upper_port_name, deembed_distance=deembed_distance)
        return {
            "cell_object": cell_object,
            "propagation_axis": axis,
            "periodic_boundaries": lattice["boundaries"],
            "floquet_ports": [lower, upper],
            "port_faces": {"lower": lower_face, "upper": upper_face},
        }
