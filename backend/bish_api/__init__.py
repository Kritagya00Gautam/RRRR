"""Bish backend (description.md §5, §19).

A FastAPI modular monolith around ``bish_core``. If ``bish_core`` is not
installed (``pip install -e ../core``), the sibling ``core/`` folder of this
repository is put on the import path so the app runs straight from a checkout.
"""

import importlib.util
import pathlib
import sys

if importlib.util.find_spec("bish_core") is None:  # pragma: no cover - dev convenience
    core = pathlib.Path(__file__).resolve().parents[2] / "core"
    if core.exists():
        sys.path.insert(0, str(core))

__version__ = "0.1.0"
