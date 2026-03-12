from __future__ import annotations

from pathlib import Path


DEFAULT_LAYOUT = (
    "configs",
    "data/raw/iris",
    "data/metadata",
    "data/derived/sji",
    "data/derived/spec",
    "data/derived/catalogs",
    "data/derived/timeseries",
    "docs",
    "reports/figures",
    "scripts",
    "src/iris_solar_uv_data",
)


def init_layout(project_root: Path) -> list[Path]:
    created: list[Path] = []
    for relative_path in DEFAULT_LAYOUT:
        target = project_root / relative_path
        if not target.exists():
            target.mkdir(parents=True, exist_ok=True)
            created.append(target)
    return created


def missing_layout_paths(project_root: Path) -> list[Path]:
    missing: list[Path] = []
    for relative_path in DEFAULT_LAYOUT:
        target = project_root / relative_path
        if not target.exists():
            missing.append(target)
    return missing

