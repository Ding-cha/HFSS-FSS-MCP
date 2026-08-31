"""User-editable configuration for the HFSS MCP server."""

from __future__ import annotations

import os
import sys


# Change only this line to switch the target AEDT/HFSS release.
HFSS_VERSION = "2023.1"

# Tests start the MCP server with the interpreter that is currently active.
# HFSS_MCP_PYTHON can override it for advanced/CI use.
PYTHON_EXECUTABLE = os.environ.get("HFSS_MCP_PYTHON", sys.executable)

# Empty means: discover the matching installation from Windows automatically.
# You may set an explicit Win64 folder if an installation is not registered.
AEDT_INSTALL_DIR = ""

# Default launch behavior. Each launch tool call can override the first two.
NON_GRAPHICAL = False
NEW_DESKTOP = True
CLOSE_ON_EXIT = False
STUDENT_VERSION = False
