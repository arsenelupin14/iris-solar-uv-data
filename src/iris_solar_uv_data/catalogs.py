from __future__ import annotations

import csv
import re
from pathlib import Path


EVENT_CATALOG_COLUMNS = (
    "event_id",
    "obsid",
    "obs_dir",
    "channel",
    "start_frame",
    "end_frame",
    "peak_frame",
    "duration_frames",
    "start_timestamp_utc",
    "end_timestamp_utc",
    "peak_timestamp_utc",
    "peak_intensity",
    "target_peak_intensity",
    "background_level",
    "background_at_peak",
    "baseline_intensity",
    "sigma_mad",
    "threshold_intensity",
    "roi_x",
    "roi_y",
    "roi_width",
    "roi_height",
)

MERGED_EVENT_CATALOG_COLUMNS = (
    "merged_event_id",
    "source_catalog",
    *EVENT_CATALOG_COLUMNS,
)

OBS_DIR_IN_STEM_PATTERN = re.compile(r"(\d{8}_\d{6}_\d+)")
OBSID_IN_STEM_PATTERN = re.compile(r"(\d+)")


def _infer_obs_dir_from_catalog_name(path: Path) -> str:
    match = OBS_DIR_IN_STEM_PATTERN.search(path.stem)
    if match:
        return match.group(1)
    return ""


def _infer_obsid_from_catalog_name(path: Path) -> str:
    obs_dir = _infer_obs_dir_from_catalog_name(path)
    if obs_dir:
        return obs_dir.rsplit("_", 1)[-1]
    match = OBSID_IN_STEM_PATTERN.search(path.stem)
    if match:
        return match.group(1)
    return ""


def _event_sort_key(row: dict[str, str]) -> tuple[str, str, str, int]:
    event_id_text = row.get("event_id", "")
    try:
        event_id = int(event_id_text)
    except ValueError:
        event_id = 0
    return (
        row.get("peak_timestamp_utc") or row.get("start_timestamp_utc") or "",
        row.get("obs_dir") or "",
        row.get("obsid") or "",
        event_id,
    )


def merge_event_catalogs(catalog_paths: list[Path], output_path: Path) -> tuple[int, int]:
    merged_rows: list[dict[str, str]] = []
    output_resolved = output_path.resolve()
    included_catalog_count = 0

    for path in sorted(catalog_paths):
        if path.resolve() == output_resolved:
            continue
        included_catalog_count += 1
        with path.open(newline="", encoding="utf-8") as handle:
            reader = csv.DictReader(handle)
            for row in reader:
                if not any((value or "").strip() for value in row.values()):
                    continue
                normalized = {column: row.get(column, "") for column in EVENT_CATALOG_COLUMNS}
                if not normalized["obs_dir"]:
                    normalized["obs_dir"] = _infer_obs_dir_from_catalog_name(path)
                if not normalized["obsid"]:
                    normalized["obsid"] = _infer_obsid_from_catalog_name(path)
                normalized["source_catalog"] = path.name
                merged_rows.append(normalized)

    merged_rows.sort(key=_event_sort_key)
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=MERGED_EVENT_CATALOG_COLUMNS)
        writer.writeheader()
        for merged_event_id, row in enumerate(merged_rows, start=1):
            writer.writerow({"merged_event_id": merged_event_id, **row})

    return included_catalog_count, len(merged_rows)
