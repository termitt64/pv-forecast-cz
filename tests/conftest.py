# Copyright (c) 2025-2026 Martin Petera (termitt64)
# SPDX-License-Identifier: MIT

"""Make integration submodules importable without running the package __init__.py.

The package __init__ pulls in aiohttp, which is not needed by the pure-logic
modules under test.
"""

import sys
import types
from pathlib import Path

_ROOT = Path(__file__).resolve().parent.parent / "custom_components"

for _name, _path in (
    ("custom_components", _ROOT),
    ("custom_components.pv_forecast_cz", _ROOT / "pv_forecast_cz"),
):
    if _name not in sys.modules:
        _pkg = types.ModuleType(_name)
        _pkg.__path__ = [str(_path)]
        sys.modules[_name] = _pkg
