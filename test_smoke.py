"""Offline smoke tests: no HFSS process or license is started."""

from __future__ import annotations

import json
import sys

import config
from hfss_backend import HfssWorker, list_installations, normalize_version


def main() -> int:
    assert normalize_version("2023.1").env_code == "231"
    assert normalize_version("2025 R1").display == "2025.1"
    assert normalize_version("251").numeric == "25.1"
    worker = HfssWorker()
    status = worker.call("status")
    expected = normalize_version(config.HFSS_VERSION).display
    assert status["configured_hfss_version"] == expected
    assert expected in list_installations(), (
        f"Configured HFSS {expected} was not detected. "
        "Install it or set AEDT_INSTALL_DIR in config.py."
    )
    print(json.dumps(status, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())

