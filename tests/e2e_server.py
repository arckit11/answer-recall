"""Serve the built UI against throwaway data for Playwright: `python -m tests.e2e_server PORT`."""

import sys
import tempfile
from pathlib import Path

import uvicorn

from tests import app_fixture

if __name__ == "__main__":
    with tempfile.TemporaryDirectory() as folder:
        app = app_fixture.build(Path(folder))
        uvicorn.run(app, host="127.0.0.1", port=int(sys.argv[1]), log_level="warning")
