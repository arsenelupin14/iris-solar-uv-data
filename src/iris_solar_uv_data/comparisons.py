from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from pathlib import Path


SUMMARY_COLUMNS = (
    "obsid",
    "obs_dir",
    "channel",
    "frame_count",
    "frame_height",
    "frame_width",
    "start_timestamp_utc",
    "end_timestamp_utc",
    "reference_frame_index",
    "target_roi_x",
    "target_roi_y",
    "target_roi_width",
    "target_roi_height",
    "background_roi_x",
    "background_roi_y",
    "background_roi_width",
    "background_roi_height",
    "baseline_intensity",
    "sigma_mad",
    "threshold_intensity",
    "event_count",
    "valid_frame_count",
    "missing_frame_count",
    "min_valid_fraction",
    "median_valid_fraction",
    "max_frame_p99_intensity",
    "peak_net_frame",
    "peak_timestamp_utc",
    "peak_net_intensity",
    "target_peak_intensity",
    "background_at_peak",
    "median_target_intensity",
    "median_background_intensity",
)

PAIR_COMPARISON_COLUMNS = (
    "shared_obsid",
    "first_obs_dir",
    "second_obs_dir",
    "first_frame_count",
    "second_frame_count",
    "frame_count_delta_second_minus_first",
    "first_event_count",
    "second_event_count",
    "event_count_delta_second_minus_first",
    "first_peak_net_intensity",
    "second_peak_net_intensity",
    "peak_net_delta_second_minus_first",
    "first_threshold_intensity",
    "second_threshold_intensity",
    "threshold_delta_second_minus_first",
    "first_median_valid_fraction",
    "second_median_valid_fraction",
    "median_valid_fraction_delta_second_minus_first",
    "first_missing_frame_count",
    "second_missing_frame_count",
    "missing_frame_count_delta_second_minus_first",
    "first_reference_frame_index",
    "second_reference_frame_index",
    "target_roi_center_shift_pixels",
    "background_roi_center_shift_pixels",
    "first_peak_timestamp_utc",
    "second_peak_timestamp_utc",
    "stronger_peak_obs_dir",
    "more_events_obs_dir",
)


@dataclass(slots=True)
class SjiObsPairComparison:
    shared_obsid: str
    first_obs_dir: str
    second_obs_dir: str
    first_event_count: int
    second_event_count: int
    first_peak_net_intensity: float
    second_peak_net_intensity: float
    first_threshold_intensity: float
    second_threshold_intensity: float
    target_roi_center_shift_pixels: float
    background_roi_center_shift_pixels: float
    output_path: Path


def _read_single_row_csv(path: Path, expected_columns: tuple[str, ...]) -> dict[str, str]:
    with path.open(newline="", encoding="utf-8") as handle:
        reader = csv.DictReader(handle)
        row = next(reader, None)
        if row is None:
            raise RuntimeError(f"No rows were found in {path}.")
        return {column: row.get(column, "") for column in expected_columns}


def _as_int(row: dict[str, str], key: str) -> int:
    value = (row.get(key) or "").strip()
    if not value:
        return 0
    return int(value)


def _as_float(row: dict[str, str], key: str) -> float:
    value = (row.get(key) or "").strip()
    if not value:
        return float("nan")
    return float(value)


def _format_float(value: float) -> str:
    if not math.isfinite(value):
        return ""
    return f"{value:.6f}"


def _delta_second_minus_first(first_value: float, second_value: float) -> float:
    if not math.isfinite(first_value) or not math.isfinite(second_value):
        return float("nan")
    return second_value - first_value


def _roi_center(row: dict[str, str], prefix: str) -> tuple[float, float]:
    x = _as_float(row, f"{prefix}_x")
    y = _as_float(row, f"{prefix}_y")
    width = _as_float(row, f"{prefix}_width")
    height = _as_float(row, f"{prefix}_height")
    return x + (width / 2.0), y + (height / 2.0)


def _roi_center_shift(first_row: dict[str, str], second_row: dict[str, str], prefix: str) -> float:
    first_center = _roi_center(first_row, prefix)
    second_center = _roi_center(second_row, prefix)
    return math.dist(first_center, second_center)


def _stronger_peak_obs_dir(first_row: dict[str, str], second_row: dict[str, str]) -> str:
    first_peak = _as_float(first_row, "peak_net_intensity")
    second_peak = _as_float(second_row, "peak_net_intensity")
    if not math.isfinite(first_peak) and not math.isfinite(second_peak):
        return ""
    if not math.isfinite(second_peak) or first_peak >= second_peak:
        return first_row["obs_dir"]
    return second_row["obs_dir"]


def _more_events_obs_dir(first_row: dict[str, str], second_row: dict[str, str]) -> str:
    first_events = _as_int(first_row, "event_count")
    second_events = _as_int(second_row, "event_count")
    if first_events == second_events:
        return ""
    if first_events > second_events:
        return first_row["obs_dir"]
    return second_row["obs_dir"]


def load_sji_analysis_summary(path: Path) -> dict[str, str]:
    return _read_single_row_csv(path, SUMMARY_COLUMNS)


def build_sji_analysis_pair_comparison_row(
    first_row: dict[str, str],
    second_row: dict[str, str],
) -> dict[str, str]:
    shared_obsid = ""
    if first_row["obsid"] and first_row["obsid"] == second_row["obsid"]:
        shared_obsid = first_row["obsid"]

    return {
        "shared_obsid": shared_obsid,
        "first_obs_dir": first_row["obs_dir"],
        "second_obs_dir": second_row["obs_dir"],
        "first_frame_count": str(_as_int(first_row, "frame_count")),
        "second_frame_count": str(_as_int(second_row, "frame_count")),
        "frame_count_delta_second_minus_first": str(
            _as_int(second_row, "frame_count") - _as_int(first_row, "frame_count")
        ),
        "first_event_count": str(_as_int(first_row, "event_count")),
        "second_event_count": str(_as_int(second_row, "event_count")),
        "event_count_delta_second_minus_first": str(
            _as_int(second_row, "event_count") - _as_int(first_row, "event_count")
        ),
        "first_peak_net_intensity": _format_float(_as_float(first_row, "peak_net_intensity")),
        "second_peak_net_intensity": _format_float(_as_float(second_row, "peak_net_intensity")),
        "peak_net_delta_second_minus_first": _format_float(
            _delta_second_minus_first(
                _as_float(first_row, "peak_net_intensity"),
                _as_float(second_row, "peak_net_intensity"),
            )
        ),
        "first_threshold_intensity": _format_float(_as_float(first_row, "threshold_intensity")),
        "second_threshold_intensity": _format_float(_as_float(second_row, "threshold_intensity")),
        "threshold_delta_second_minus_first": _format_float(
            _delta_second_minus_first(
                _as_float(first_row, "threshold_intensity"),
                _as_float(second_row, "threshold_intensity"),
            )
        ),
        "first_median_valid_fraction": _format_float(_as_float(first_row, "median_valid_fraction")),
        "second_median_valid_fraction": _format_float(_as_float(second_row, "median_valid_fraction")),
        "median_valid_fraction_delta_second_minus_first": _format_float(
            _delta_second_minus_first(
                _as_float(first_row, "median_valid_fraction"),
                _as_float(second_row, "median_valid_fraction"),
            )
        ),
        "first_missing_frame_count": str(_as_int(first_row, "missing_frame_count")),
        "second_missing_frame_count": str(_as_int(second_row, "missing_frame_count")),
        "missing_frame_count_delta_second_minus_first": str(
            _as_int(second_row, "missing_frame_count") - _as_int(first_row, "missing_frame_count")
        ),
        "first_reference_frame_index": str(_as_int(first_row, "reference_frame_index")),
        "second_reference_frame_index": str(_as_int(second_row, "reference_frame_index")),
        "target_roi_center_shift_pixels": _format_float(_roi_center_shift(first_row, second_row, "target_roi")),
        "background_roi_center_shift_pixels": _format_float(
            _roi_center_shift(first_row, second_row, "background_roi")
        ),
        "first_peak_timestamp_utc": first_row["peak_timestamp_utc"],
        "second_peak_timestamp_utc": second_row["peak_timestamp_utc"],
        "stronger_peak_obs_dir": _stronger_peak_obs_dir(first_row, second_row),
        "more_events_obs_dir": _more_events_obs_dir(first_row, second_row),
    }


def compare_sji_analysis_summaries(
    first_summary_path: Path,
    second_summary_path: Path,
    output_path: Path,
) -> SjiObsPairComparison:
    first_row = load_sji_analysis_summary(first_summary_path)
    second_row = load_sji_analysis_summary(second_summary_path)
    output_row = build_sji_analysis_pair_comparison_row(first_row, second_row)
    shared_obsid = output_row["shared_obsid"]

    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=PAIR_COMPARISON_COLUMNS)
        writer.writeheader()
        writer.writerow(output_row)

    return SjiObsPairComparison(
        shared_obsid=shared_obsid,
        first_obs_dir=first_row["obs_dir"],
        second_obs_dir=second_row["obs_dir"],
        first_event_count=_as_int(first_row, "event_count"),
        second_event_count=_as_int(second_row, "event_count"),
        first_peak_net_intensity=_as_float(first_row, "peak_net_intensity"),
        second_peak_net_intensity=_as_float(second_row, "peak_net_intensity"),
        first_threshold_intensity=_as_float(first_row, "threshold_intensity"),
        second_threshold_intensity=_as_float(second_row, "threshold_intensity"),
        target_roi_center_shift_pixels=_roi_center_shift(first_row, second_row, "target_roi"),
        background_roi_center_shift_pixels=_roi_center_shift(first_row, second_row, "background_roi"),
        output_path=output_path,
    )
