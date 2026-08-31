@echo off
setlocal
for /f "delims=" %%I in ('python -c "import sys; print(sys.executable)"') do set "PYTHON_EXE=%%I"
if not defined PYTHON_EXE (
  echo Python was not found. Activate the intended virtual environment first.
  exit /b 1
)

codex mcp add hfss -- "%PYTHON_EXE%" "%~dp0server.py"
if errorlevel 1 (
  echo.
  echo Registration was not changed. If hfss already exists, remove or update it first.
  exit /b 1
)
echo.
echo HFSS MCP registered. Restart Codex to load it.
