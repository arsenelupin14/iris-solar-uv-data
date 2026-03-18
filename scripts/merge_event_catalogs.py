#!/usr/bin/env python3
from __future__ import annotations

import sys
from pathlib import Path


PROJECT_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(PROJECT_ROOT / "src"))

from iris_solar_uv_data.cli import main


if __name__ == "__main__":
    sys.argv = [sys.argv[0], "merge-event-catalogs", "--root", str(PROJECT_ROOT), *sys.argv[1:]]
    raise SystemExit(main())
