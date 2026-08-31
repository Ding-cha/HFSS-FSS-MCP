"""Version-compatible PyAEDT backend used by the MCP tool layer."""

from __future__ import annotations

import importlib.metadata
import inspect
import math
import os
import queue
import re
import string
import sys
import threading
from concurrent.futures import Future
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Callable

import config
from hfss_fss import FssMixin


@dataclass(frozen=True)
class AedtVersion:
    display: str
    numeric: str
    env_code: str


def normalize_version(value: str) -> AedtVersion:
    """Normalize forms such as 2023.1, 2023 R1, 23.1, and 231."""
    text = str(value).strip().upper().replace("R", ".")
    numbers = re.findall(r"\d+", text)
    if len(numbers) >= 2:
        year = int(numbers[0])
        release = int(numbers[1])
        if year < 100:
            year += 2000
    elif len(numbers) == 1 and len(numbers[0]) == 3:
        year = 2000 + int(numbers[0][:2])
        release = int(numbers[0][2])
    else:
        raise ValueError(
            f"Unsupported HFSS version {value!r}. Use a value such as '2023.1' or '2025.1'."
        )
    if not 2000 <= year <= 2099 or release < 1:
        raise ValueError(f"Unsupported HFSS version {value!r}.")
    short_year = year - 2000
    return AedtVersion(
        display=f"{year}.{release}",
        numeric=f"{short_year}.{release}",
        env_code=f"{short_year:02d}{release}",
    )


def _registry_installations() -> dict[str, str]:
    """Return registered Ansys Electromagnetics versions and Win64 paths."""
    if os.name != "nt":
        return {}
    try:
        import winreg
    except ImportError:
        return {}

    installations: dict[str, str] = {}
    roots = (
        (winreg.HKEY_LOCAL_MACHINE, r"SOFTWARE\Microsoft\Windows\CurrentVersion\Uninstall"),
        (
            winreg.HKEY_LOCAL_MACHINE,
            r"SOFTWARE\WOW6432Node\Microsoft\Windows\CurrentVersion\Uninstall",
        ),
    )
    for hive, root_name in roots:
        try:
            root = winreg.OpenKey(hive, root_name)
        except OSError:
            continue
        with root:
            index = 0
            while True:
                try:
                    child_name = winreg.EnumKey(root, index)
                    index += 1
                except OSError:
                    break
                try:
                    with winreg.OpenKey(root, child_name) as child:
                        name = str(winreg.QueryValueEx(child, "DisplayName")[0])
                        if "ANSYS ELECTROMAGNETICS" not in name.upper():
                            continue
                        version = str(winreg.QueryValueEx(child, "DisplayVersion")[0])
                        location = str(winreg.QueryValueEx(child, "InstallLocation")[0])
                except OSError:
                    continue
                match = re.match(r"(\d{2})\.(\d+)", version)
                if match and location:
                    display = f"20{match.group(1)}.{int(match.group(2))}"
                    installations[display] = str(Path(location))
    return installations


def list_installations() -> dict[str, str]:
    """Discover AEDT installations from registry, environment, and common roots."""
    found = _registry_installations()
    for name, value in os.environ.items():
        match = re.fullmatch(r"ANSYSEM_ROOT(\d{3})", name.upper())
        if match and value:
            code = match.group(1)
            found.setdefault(f"20{code[:2]}.{int(code[2:])}", value)

    common_parents = [
        Path(r"C:\Program Files\AnsysEM"),
        Path(r"C:\Program Files\ANSYS Inc"),
    ]
    if os.name == "nt":
        # Also support compact/custom layouts such as D:\HFSS\v231\Win64
        # without baking one user's drive letter into the public project.
        common_parents.extend(Path(f"{letter}:\\HFSS") for letter in string.ascii_uppercase)
    for parent in common_parents:
        if not parent.is_dir():
            continue
        for win64 in parent.glob("v*/Win64"):
            match = re.fullmatch(r"v(\d{3})", win64.parent.name, re.IGNORECASE)
            if match:
                code = match.group(1)
                found.setdefault(f"20{code[:2]}.{int(code[2:])}", str(win64))
    return dict(sorted(found.items()))


def configure_install_environment() -> tuple[AedtVersion, str]:
    """Select the configured AEDT installation and expose it to PyAEDT."""
    version = normalize_version(config.HFSS_VERSION)
    install_dir = str(config.AEDT_INSTALL_DIR).strip()
    if not install_dir:
        install_dir = list_installations().get(version.display, "")
    if not install_dir or not Path(install_dir).is_dir():
        available = ", ".join(list_installations()) or "none"
        raise FileNotFoundError(
            f"HFSS {version.display} is not installed or registered. "
            f"Detected versions: {available}. Install it, or set AEDT_INSTALL_DIR in config.py."
        )
    os.environ[f"ANSYSEM_ROOT{version.env_code}"] = install_dir
    return version, install_dir


def _json_value(value: Any) -> Any:
    """Convert PyAEDT/numpy/COM values to MCP-safe JSON values."""
    if value is None or isinstance(value, (str, int, bool)):
        return value
    if isinstance(value, float):
        return value if math.isfinite(value) else str(value)
    if isinstance(value, dict):
        return {str(k): _json_value(v) for k, v in value.items()}
    if isinstance(value, (list, tuple, set)):
        return [_json_value(v) for v in value]
    if hasattr(value, "tolist"):
        return _json_value(value.tolist())
    if hasattr(value, "magnitude") and hasattr(value, "units"):
        return {"value": _json_value(value.magnitude), "unit": str(value.units)}
    return str(value)


def _maybe_call(value: Any) -> Any:
    return value() if callable(value) else value


class HfssBackend(FssMixin):
    """All methods run on one dedicated worker thread."""

    def __init__(self) -> None:
        self.app: Any | None = None
        self.install_dir = ""
        self.version = normalize_version(config.HFSS_VERSION)

    def _require_app(self) -> Any:
        if self.app is None:
            raise RuntimeError("HFSS is not connected. Call hfss_launch or hfss_connect first.")
        return self.app

    def _load_hfss_class(self) -> type:
        try:
            from ansys.aedt.core import Hfss

            return Hfss
        except ImportError:
            from pyaedt import Hfss

            return Hfss

    @staticmethod
    def _compatible_constructor_kwargs(hfss_class: type, values: dict[str, Any]) -> dict[str, Any]:
        parameters = inspect.signature(hfss_class).parameters
        aliases = {
            "project": ("project", "projectname"),
            "design": ("design", "designname"),
            "version": ("version", "specified_version"),
            "non_graphical": ("non_graphical",),
            "new_desktop": ("new_desktop", "new_desktop_session"),
            "close_on_exit": ("close_on_exit",),
            "student_version": ("student_version",),
        }
        output: dict[str, Any] = {}
        for canonical, candidate_names in aliases.items():
            for candidate in candidate_names:
                if candidate in parameters:
                    output[candidate] = values[canonical]
                    break
        return output

    def _open(
        self,
        project: str = "",
        design: str = "",
        *,
        new_desktop: bool,
        non_graphical: bool,
    ) -> dict[str, Any]:
        if self.app is not None:
            raise RuntimeError("HFSS is already connected. Call hfss_close before opening another session.")
        self.version, self.install_dir = configure_install_environment()
        hfss_class = self._load_hfss_class()
        values = {
            "project": project or None,
            "design": design or None,
            "version": self.version.display,
            "non_graphical": non_graphical,
            "new_desktop": new_desktop,
            "close_on_exit": bool(config.CLOSE_ON_EXIT),
            "student_version": bool(config.STUDENT_VERSION),
        }
        kwargs = self._compatible_constructor_kwargs(hfss_class, values)
        self.app = hfss_class(**kwargs)
        return self.project_info()

    def status(self) -> dict[str, Any]:
        try:
            pyaedt_version = importlib.metadata.version("pyaedt")
        except importlib.metadata.PackageNotFoundError:
            pyaedt_version = "not installed"
        installations = list_installations()
        data: dict[str, Any] = {
            "connected": self.app is not None,
            "configured_hfss_version": normalize_version(config.HFSS_VERSION).display,
            "configured_install_dir": config.AEDT_INSTALL_DIR or "auto",
            "resolved_install_dir": self.install_dir or installations.get(self.version.display, ""),
            "installed_versions": installations,
            "python_executable": sys.executable,
            "pyaedt_version": pyaedt_version,
            "worker_thread_id": threading.get_ident(),
        }
        if self.app is not None:
            data["session"] = self.project_info()
        return data

    def launch(
        self,
        project_path: str = "",
        design_name: str = "",
        non_graphical: bool | None = None,
        new_desktop: bool | None = None,
    ) -> dict[str, Any]:
        if project_path:
            path = Path(project_path).expanduser()
            if not path.is_file():
                raise FileNotFoundError(f"HFSS project does not exist: {path}")
            project_path = str(path.resolve())
        return self._open(
            project_path,
            design_name,
            new_desktop=bool(config.NEW_DESKTOP if new_desktop is None else new_desktop),
            non_graphical=bool(config.NON_GRAPHICAL if non_graphical is None else non_graphical),
        )

    def connect(self, project_name: str = "", design_name: str = "") -> dict[str, Any]:
        return self._open(
            project_name,
            design_name,
            new_desktop=False,
            non_graphical=bool(config.NON_GRAPHICAL),
        )

    def project_info(self) -> dict[str, Any]:
        app = self._require_app()
        fields = ("project_name", "design_name", "solution_type", "setup_name")
        info = {name: _json_value(_maybe_call(getattr(app, name, None))) for name in fields}
        info["project_file"] = _json_value(getattr(app, "project_file", None))
        info["designs"] = self.list_designs()
        info["setups"] = self.list_setups()
        info["analysis_sweeps"] = _json_value(
            _maybe_call(getattr(app, "existing_analysis_sweeps", []))
        )
        return info

    def list_designs(self) -> list[str]:
        app = self._require_app()
        designs = _maybe_call(getattr(app, "design_list", [])) or []
        return [str(item) for item in designs]

    def activate_design(self, design_name: str) -> dict[str, Any]:
        app = self._require_app()
        if design_name not in self.list_designs():
            raise ValueError(f"Design {design_name!r} was not found. Available: {self.list_designs()}")
        result = app.set_active_design(design_name)
        if result is False:
            raise RuntimeError(f"PyAEDT could not activate design {design_name!r}.")
        return self.project_info()

    def list_setups(self) -> list[str]:
        app = self._require_app()
        names = _maybe_call(getattr(app, "setup_names", [])) or []
        return [str(item) for item in names]

    def get_variables(self, scope: str = "all") -> dict[str, str]:
        app = self._require_app()
        scope = scope.lower()
        if scope not in {"all", "project", "design"}:
            raise ValueError("scope must be 'all', 'project', or 'design'.")
        manager = app.variable_manager
        names: list[str] = []
        if scope in {"all", "project"}:
            names.extend(str(name) for name in getattr(manager, "project_variable_names", []))
        if scope in {"all", "design"}:
            names.extend(str(name) for name in getattr(manager, "design_variable_names", []))
        return {name: str(manager.get_expression(name)) for name in dict.fromkeys(names)}

    def set_variable(
        self,
        name: str,
        expression: str,
        scope: str = "design",
        sweep: bool = True,
    ) -> dict[str, Any]:
        app = self._require_app()
        scope = scope.lower()
        if scope not in {"project", "design"}:
            raise ValueError("scope must be 'project' or 'design'.")
        variable_name = name if scope == "design" else (name if name.startswith("$") else f"${name}")
        if scope == "design" and variable_name.startswith("$"):
            variable_name = variable_name[1:]
        ok = app.variable_manager.set_variable(variable_name, expression=expression, sweep=sweep)
        if ok is False:
            raise RuntimeError(f"PyAEDT could not set {variable_name!r}.")
        return {"name": variable_name, "expression": expression, "scope": scope, "sweep": sweep}

    def analyze(
        self,
        setup: str = "",
        cores: int | None = None,
        tasks: int | None = None,
        gpus: int | None = None,
    ) -> dict[str, Any]:
        app = self._require_app()
        kwargs = {"setup": setup or None, "cores": cores, "tasks": tasks, "gpus": gpus, "blocking": True}
        accepted = inspect.signature(app.analyze).parameters
        kwargs = {key: value for key, value in kwargs.items() if key in accepted and value is not None}
        ok = app.analyze(**kwargs)
        if ok is False:
            raise RuntimeError("HFSS analysis failed. Check the AEDT message manager and server log.")
        return {"ok": True, "setup": setup or "all", "project": app.project_name, "design": app.design_name}

    def solution_data(
        self,
        expressions: list[str],
        setup_sweep_name: str = "",
        domain: str = "Sweep",
        variations: dict[str, list[str]] | None = None,
        primary_sweep_variable: str = "Freq",
        formula: str = "db20",
    ) -> dict[str, Any]:
        app = self._require_app()
        if not expressions:
            raise ValueError("At least one expression is required, for example ['S(1,1)'].")
        data = app.post.get_solution_data(
            expressions=expressions,
            setup_sweep_name=setup_sweep_name or None,
            domain=domain or None,
            variations=variations,
            primary_sweep_variable=primary_sweep_variable or None,
        )
        if not data:
            raise RuntimeError("HFSS returned no solution data for the requested expressions.")
        curves: dict[str, Any] = {}
        for expression in expressions:
            if hasattr(data, "get_expression_data"):
                sweep, values = data.get_expression_data(expression, formula=formula)
                curves[expression] = {"sweep": _json_value(sweep), "values": _json_value(values)}
            else:
                sweep = getattr(data, "primary_sweep_values", [])
                accessor = getattr(data, "data_real")
                curves[expression] = {
                    "sweep": _json_value(sweep),
                    "values": _json_value(accessor(expression)),
                }
        return {
            "primary_sweep": str(getattr(data, "primary_sweep", primary_sweep_variable)),
            "formula": formula,
            "curves": curves,
        }

    def export_touchstone(
        self,
        output_file: str,
        setup: str = "",
        sweep: str = "",
    ) -> dict[str, Any]:
        app = self._require_app()
        path = Path(output_file).expanduser().resolve()
        path.parent.mkdir(parents=True, exist_ok=True)
        ok = app.export_touchstone(
            setup=setup or None,
            sweep=sweep or None,
            output_file=str(path),
        )
        if ok is False:
            raise RuntimeError("Touchstone export failed.")
        return {"ok": True, "output_file": str(path)}

    def save_project(self, file_path: str = "") -> dict[str, Any]:
        app = self._require_app()
        target = ""
        if file_path:
            path = Path(file_path).expanduser().resolve()
            path.parent.mkdir(parents=True, exist_ok=True)
            target = str(path)
        ok = app.save_project(target or None, overwrite=True)
        if ok is False:
            raise RuntimeError("HFSS project save failed.")
        return {"ok": True, "project_file": target or str(getattr(app, "project_file", ""))}

    def close(self, save: bool = True, close_desktop: bool = False) -> dict[str, Any]:
        app = self._require_app()
        project_name = str(getattr(app, "project_name", ""))
        try:
            if close_desktop:
                app.release_desktop(close_projects=True, close_desktop=True)
            else:
                app.close_project(project_name or None, save=save)
        finally:
            self.app = None
        return {"ok": True, "project": project_name, "saved": save, "desktop_closed": close_desktop}


class HfssWorker:
    """Serialize every HFSS call onto one long-lived Windows thread."""

    def __init__(self) -> None:
        self._jobs: queue.Queue[tuple[str, tuple[Any, ...], dict[str, Any], Future[Any]] | None] = queue.Queue()
        self._thread = threading.Thread(target=self._run, name="hfss-mcp-worker", daemon=True)
        self._thread.start()

    def _run(self) -> None:
        backend = HfssBackend()
        while True:
            job = self._jobs.get()
            if job is None:
                break
            method_name, args, kwargs, future = job
            if not future.set_running_or_notify_cancel():
                continue
            try:
                method: Callable[..., Any] = getattr(backend, method_name)
                future.set_result(method(*args, **kwargs))
            except BaseException as exc:
                future.set_exception(exc)

    def call(self, method_name: str, *args: Any, **kwargs: Any) -> Any:
        future: Future[Any] = Future()
        self._jobs.put((method_name, args, kwargs, future))
        return future.result()
