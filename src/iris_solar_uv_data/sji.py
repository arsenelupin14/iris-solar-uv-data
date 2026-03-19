from __future__ import annotations

import csv
import math
import statistics
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any

from iris_solar_uv_data.metadata import infer_channel_from_name, infer_obs_dir_from_name, infer_obsid_from_name


TIME_START_KEYS = ("STARTOBS", "DATE_OBS", "DATE-BEG", "TSTART")
CADENCE_KEYS = ("CADEX_AV", "CADPL_AV", "CDELT3", "TIMEDEL")
OBS_ID_KEYS = ("OBSID", "OBS_ID")
CHANNEL_KEYS = ("TDESC1", "TWAVE1")
AUTO_ROI_MIN_FRAME_COVERAGE = 0.75


@dataclass(slots=True)
class RoiBounds:
    x: int
    y: int
    width: int
    height: int

    @property
    def x_stop(self) -> int:
        return self.x + self.width

    @property
    def y_stop(self) -> int:
        return self.y + self.height

    def as_text(self) -> str:
        return f"{self.x},{self.y},{self.width},{self.height}"


@dataclass(slots=True)
class QuicklookResult:
    frame_count: int
    figure_path: Path
    series_path: Path
    frame_shape: tuple[int, int]


@dataclass(slots=True)
class FrameStatistic:
    frame_index: int
    timestamp_utc: str
    valid_fraction: float
    valid_pixel_count: int
    mean_intensity: float
    median_intensity: float
    p95_intensity: float
    p99_intensity: float
    max_intensity: float


@dataclass(slots=True)
class DetectedEvent:
    event_id: int
    obsid: str
    obs_dir: str
    channel: str
    start_frame: int
    end_frame: int
    peak_frame: int
    duration_frames: int
    start_timestamp_utc: str
    end_timestamp_utc: str
    peak_timestamp_utc: str
    peak_intensity: float
    target_peak_intensity: float
    background_level: float
    background_at_peak: float
    baseline_intensity: float
    sigma_mad: float
    threshold_intensity: float
    roi_x: int
    roi_y: int
    roi_width: int
    roi_height: int


@dataclass(slots=True)
class SjiAnalysisResult:
    frame_count: int
    frame_shape: tuple[int, int]
    reference_frame_index: int
    target_roi: RoiBounds
    background_roi: RoiBounds
    event_count: int
    baseline_intensity: float
    sigma_mad: float
    threshold_intensity: float
    figure_path: Path
    timeseries_path: Path
    frame_stats_path: Path
    events_path: Path
    summary_path: Path


@dataclass(slots=True)
class SjiAnalysisSummary:
    obsid: str
    obs_dir: str
    channel: str
    frame_count: int
    frame_height: int
    frame_width: int
    start_timestamp_utc: str
    end_timestamp_utc: str
    reference_frame_index: int
    target_roi_x: int
    target_roi_y: int
    target_roi_width: int
    target_roi_height: int
    background_roi_x: int
    background_roi_y: int
    background_roi_width: int
    background_roi_height: int
    baseline_intensity: float
    sigma_mad: float
    threshold_intensity: float
    event_count: int
    valid_frame_count: int
    missing_frame_count: int
    min_valid_fraction: float
    median_valid_fraction: float
    max_frame_p99_intensity: float
    peak_net_frame: int
    peak_timestamp_utc: str
    peak_net_intensity: float
    target_peak_intensity: float
    background_at_peak: float
    median_target_intensity: float
    median_background_intensity: float


def parse_roi(roi_text: str) -> RoiBounds:
    parts = [part.strip() for part in roi_text.split(",")]
    if len(parts) != 4:
        raise ValueError("ROI must use the format x,y,width,height.")
    x, y, width, height = (int(part) for part in parts)
    if width <= 0 or height <= 0:
        raise ValueError("ROI width and height must be positive integers.")
    if x < 0 or y < 0:
        raise ValueError("ROI x and y must be non-negative integers.")
    return RoiBounds(x=x, y=y, width=width, height=height)


def parse_roi_size(size_text: str) -> tuple[int, int]:
    parts = [part.strip() for part in size_text.split(",")]
    if len(parts) != 2:
        raise ValueError("ROI size must use the format width,height.")
    width, height = (int(part) for part in parts)
    if width <= 0 or height <= 0:
        raise ValueError("ROI width and height must be positive integers.")
    return width, height


def _load_analysis_modules():
    try:
        from astropy.io import fits
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "astropy is required for SJI analysis. Install dependencies with "
            "`pip install -e .[analysis]`."
        ) from exc

    try:
        import numpy as np
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "numpy is required for SJI analysis. Install dependencies with "
            "`pip install -e .[analysis]`."
        ) from exc

    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.patches import Rectangle
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "matplotlib is required for SJI plotting. Install dependencies with "
            "`pip install -e .[analysis]`."
        ) from exc

    return fits, np, plt, Rectangle


def _first_data_hdu(hdul: Any):
    for hdu in hdul:
        data = getattr(hdu, "data", None)
        if data is not None and hasattr(data, "shape"):
            return hdu
    raise RuntimeError("No image data HDU was found in the FITS file.")


def _normalize_cube(np: Any, data: Any) -> Any:
    cube = np.asarray(data, dtype=float)
    cube = np.squeeze(cube)
    if cube.ndim == 2:
        return cube[np.newaxis, :, :]
    if cube.ndim != 3:
        raise RuntimeError(f"Expected a 2D or 3D SJI array, found shape {cube.shape}.")
    return cube


def load_sji_cube(path: Path) -> tuple[Any, dict[str, str], dict[str, str]]:
    fits, np, _, _ = _load_analysis_modules()
    with fits.open(path, memmap=False) as hdul:
        primary_header = dict(hdul[0].header)
        data_hdu = _first_data_hdu(hdul)
        header = dict(data_hdu.header)
        cube = _normalize_cube(np, data_hdu.data)
    return cube, primary_header, header


def _header_value(*headers: dict[str, Any], keys: tuple[str, ...], default: str = "") -> str:
    for header in headers:
        for key in keys:
            value = header.get(key)
            if value in (None, ""):
                continue
            return str(value).strip()
    return default


def _parse_timestamp(value: str) -> datetime | None:
    if not value:
        return None
    normalized = value.strip().replace("Z", "+00:00")
    try:
        return datetime.fromisoformat(normalized)
    except ValueError:
        return None


def infer_frame_times(primary_header: dict[str, Any], header: dict[str, Any], frame_count: int) -> list[str]:
    start_value = _header_value(primary_header, header, keys=TIME_START_KEYS)
    cadence_value = _header_value(primary_header, header, keys=CADENCE_KEYS)
    start_time = _parse_timestamp(start_value)
    try:
        cadence_s = float(cadence_value)
    except (TypeError, ValueError):
        cadence_s = 0.0

    if start_time is None or cadence_s <= 0:
        return ["" for _ in range(frame_count)]

    return [(start_time + timedelta(seconds=index * cadence_s)).isoformat() for index in range(frame_count)]


def _validate_roi_bounds(roi: RoiBounds, frame_width: int, frame_height: int) -> None:
    if roi.x_stop > frame_width or roi.y_stop > frame_height:
        raise RuntimeError(
            f"ROI {roi.as_text()} exceeds frame bounds {frame_width}x{frame_height}."
        )


def _mask_invalid_values(np: Any, array: Any, invalid_floor: float | None) -> Any:
    masked = np.asarray(array, dtype=float).copy()
    if invalid_floor is not None:
        masked[masked <= invalid_floor] = np.nan
    return masked


def _format_float(value: float) -> str:
    if not math.isfinite(value):
        return ""
    return f"{value:.6f}"


def extract_roi_mean_series(cube: Any, roi: RoiBounds, invalid_floor: float | None = None) -> Any:
    _, np, _, _ = _load_analysis_modules()
    frame_count, height, width = cube.shape
    _validate_roi_bounds(roi, width, height)

    roi_cube = _mask_invalid_values(np, cube[:, roi.y : roi.y_stop, roi.x : roi.x_stop], invalid_floor)
    valid = np.isfinite(roi_cube)
    counts = valid.sum(axis=(1, 2))
    sums = np.where(valid, roi_cube, 0.0).sum(axis=(1, 2))
    series = np.full(frame_count, np.nan, dtype=float)
    nonzero = counts > 0
    series[nonzero] = sums[nonzero] / counts[nonzero]
    return series


def _intensity_limits(np: Any, frame: Any) -> tuple[float, float]:
    finite = frame[np.isfinite(frame)]
    if finite.size == 0:
        return 0.0, 1.0
    vmin = float(np.nanpercentile(finite, 1))
    vmax = float(np.nanpercentile(finite, 99))
    if vmin == vmax:
        vmax = vmin + 1.0
    return vmin, vmax


def write_roi_series_csv(
    output_path: Path,
    frame_times: list[str],
    roi_series: Any,
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(["frame_index", "timestamp_utc", "mean_intensity"])
        for index, intensity in enumerate(roi_series):
            writer.writerow([index, frame_times[index], _format_float(float(intensity))])


def save_quicklook_figure(
    output_path: Path,
    cube: Any,
    roi: RoiBounds,
    roi_series: Any,
    frame_times: list[str],
    frame_index: int,
    title: str,
) -> None:
    _, np, plt, Rectangle = _load_analysis_modules()
    frame = cube[frame_index]
    vmin, vmax = _intensity_limits(np, frame)

    figure, (image_ax, series_ax) = plt.subplots(1, 2, figsize=(14, 5), constrained_layout=True)

    image = image_ax.imshow(frame, origin="lower", cmap="magma", vmin=vmin, vmax=vmax)
    image_ax.add_patch(
        Rectangle((roi.x, roi.y), roi.width, roi.height, fill=False, edgecolor="cyan", linewidth=1.5)
    )
    image_ax.set_title(f"{title}\nFrame {frame_index}")
    image_ax.set_xlabel("X [pixel]")
    image_ax.set_ylabel("Y [pixel]")
    figure.colorbar(image, ax=image_ax, fraction=0.046, pad=0.04, label="DN")

    x_values = list(range(len(roi_series)))
    series_ax.plot(x_values, roi_series, color="#d1495b", linewidth=1.6)
    series_ax.set_title("ROI Mean Intensity")
    series_ax.set_xlabel("Frame Index")
    series_ax.set_ylabel("Mean Intensity")
    if any(frame_times):
        tick_positions = [0, len(frame_times) // 2, len(frame_times) - 1]
        tick_labels = [frame_times[position] for position in tick_positions]
        series_ax.set_xticks(tick_positions, tick_labels, rotation=20, ha="right")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output_path, dpi=160)
    plt.close(figure)


def generate_sji_quicklook_outputs(
    input_path: Path,
    roi: RoiBounds,
    frame_index: int,
    figure_path: Path,
    series_path: Path,
    title: str | None = None,
) -> QuicklookResult:
    cube, primary_header, header = load_sji_cube(input_path)
    frame_count, height, width = cube.shape
    if not 0 <= frame_index < frame_count:
        raise RuntimeError(f"Frame index {frame_index} is out of range for {frame_count} frame(s).")

    roi_series = extract_roi_mean_series(cube, roi)
    frame_times = infer_frame_times(primary_header, header, frame_count)
    plot_title = title or input_path.name
    save_quicklook_figure(figure_path, cube, roi, roi_series, frame_times, frame_index, plot_title)
    write_roi_series_csv(series_path, frame_times, roi_series)

    return QuicklookResult(
        frame_count=frame_count,
        figure_path=figure_path,
        series_path=series_path,
        frame_shape=(height, width),
    )


def compute_frame_statistics(
    cube: Any,
    frame_times: list[str],
    invalid_floor: float | None = None,
) -> list[FrameStatistic]:
    _, np, _, _ = _load_analysis_modules()
    _, height, width = cube.shape
    pixel_count = height * width
    results: list[FrameStatistic] = []
    for frame_index, frame in enumerate(cube):
        masked = _mask_invalid_values(np, frame, invalid_floor)
        valid = np.isfinite(masked)
        valid_count = int(valid.sum())
        timestamp_utc = frame_times[frame_index] if frame_index < len(frame_times) else ""
        if valid_count == 0:
            results.append(
                FrameStatistic(
                    frame_index=frame_index,
                    timestamp_utc=timestamp_utc,
                    valid_fraction=0.0,
                    valid_pixel_count=0,
                    mean_intensity=float("nan"),
                    median_intensity=float("nan"),
                    p95_intensity=float("nan"),
                    p99_intensity=float("nan"),
                    max_intensity=float("nan"),
                )
            )
            continue

        values = masked[valid]
        results.append(
            FrameStatistic(
                frame_index=frame_index,
                timestamp_utc=timestamp_utc,
                valid_fraction=valid_count / pixel_count,
                valid_pixel_count=valid_count,
                mean_intensity=float(values.mean()),
                median_intensity=float(np.median(values)),
                p95_intensity=float(np.percentile(values, 95)),
                p99_intensity=float(np.percentile(values, 99)),
                max_intensity=float(values.max()),
            )
        )
    return results


def write_frame_statistics_csv(output_path: Path, frame_stats: list[FrameStatistic]) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "frame_index",
                "timestamp_utc",
                "valid_fraction",
                "valid_pixel_count",
                "mean_intensity",
                "median_intensity",
                "p95_intensity",
                "p99_intensity",
                "max_intensity",
            ]
        )
        for stat in frame_stats:
            writer.writerow(
                [
                    stat.frame_index,
                    stat.timestamp_utc,
                    _format_float(stat.valid_fraction),
                    stat.valid_pixel_count,
                    _format_float(stat.mean_intensity),
                    _format_float(stat.median_intensity),
                    _format_float(stat.p95_intensity),
                    _format_float(stat.p99_intensity),
                    _format_float(stat.max_intensity),
                ]
            )


def _window_sums(np: Any, array: Any, window_height: int, window_width: int) -> Any:
    padded = np.pad(array, ((1, 0), (1, 0)), mode="constant", constant_values=0)
    integral = padded.cumsum(axis=0).cumsum(axis=1)
    return (
        integral[window_height:, window_width:]
        - integral[:-window_height, window_width:]
        - integral[window_height:, :-window_width]
        + integral[:-window_height, :-window_width]
    )


def _window_mean_maps(
    frame: Any,
    window_width: int,
    window_height: int,
    invalid_floor: float | None = None,
) -> tuple[Any, Any]:
    _, np, _, _ = _load_analysis_modules()
    frame_height, frame_width = frame.shape
    if window_width > frame_width or window_height > frame_height:
        raise RuntimeError(
            f"ROI size {window_width}x{window_height} exceeds frame bounds {frame_width}x{frame_height}."
        )

    masked = _mask_invalid_values(np, frame, invalid_floor)
    valid = np.isfinite(masked)
    values = np.where(valid, masked, 0.0)
    counts = valid.astype(float)
    sums = _window_sums(np, values, window_height, window_width)
    count_windows = _window_sums(np, counts, window_height, window_width)
    means = np.full(sums.shape, np.nan, dtype=float)
    nonzero = count_windows > 0
    means[nonzero] = sums[nonzero] / count_windows[nonzero]
    valid_fraction = count_windows / float(window_width * window_height)
    return means, valid_fraction


def select_peak_roi(
    frame: Any,
    roi_width: int,
    roi_height: int,
    invalid_floor: float | None = None,
    min_valid_fraction: float = 0.8,
) -> RoiBounds:
    _, np, _, _ = _load_analysis_modules()
    candidate_means, valid_fraction = _window_mean_maps(frame, roi_width, roi_height, invalid_floor)
    filtered = candidate_means.copy()
    filtered[valid_fraction < min_valid_fraction] = np.nan
    if not np.isfinite(filtered).any():
        filtered = candidate_means.copy()
        filtered[valid_fraction <= 0] = np.nan
    if not np.isfinite(filtered).any():
        raise RuntimeError("Unable to auto-select a target ROI because no valid pixels were found.")
    y, x = np.unravel_index(np.nanargmax(filtered), filtered.shape)
    return RoiBounds(x=int(x), y=int(y), width=roi_width, height=roi_height)


def _window_frame_coverage(
    cube: Any,
    roi_width: int,
    roi_height: int,
    invalid_floor: float | None,
    min_valid_fraction: float,
) -> Any:
    _, np, _, _ = _load_analysis_modules()
    coverage_sum = None
    for frame in cube:
        _, valid_fraction = _window_mean_maps(frame, roi_width, roi_height, invalid_floor)
        valid_windows = (valid_fraction >= min_valid_fraction).astype(float)
        if coverage_sum is None:
            coverage_sum = valid_windows
            continue
        coverage_sum += valid_windows
    if coverage_sum is None:
        raise RuntimeError("Unable to compute ROI coverage for an empty SJI cube.")
    return coverage_sum / float(cube.shape[0])


def select_peak_roi_from_cube(
    cube: Any,
    reference_frame_index: int,
    roi_width: int,
    roi_height: int,
    invalid_floor: float | None = None,
    min_valid_fraction: float = 0.8,
    min_frame_coverage: float = AUTO_ROI_MIN_FRAME_COVERAGE,
) -> RoiBounds:
    _, np, _, _ = _load_analysis_modules()
    candidate_means, valid_fraction = _window_mean_maps(
        cube[reference_frame_index],
        roi_width,
        roi_height,
        invalid_floor,
    )
    coverage = _window_frame_coverage(cube, roi_width, roi_height, invalid_floor, min_valid_fraction)
    filtered = candidate_means.copy()
    filtered[valid_fraction < min_valid_fraction] = np.nan
    filtered[coverage < min_frame_coverage] = np.nan
    if not np.isfinite(filtered).any():
        return select_peak_roi(cube[reference_frame_index], roi_width, roi_height, invalid_floor, min_valid_fraction)
    y, x = np.unravel_index(np.nanargmax(filtered), filtered.shape)
    return RoiBounds(x=int(x), y=int(y), width=roi_width, height=roi_height)


def _overlap_mask(candidate_shape: tuple[int, int], target_roi: RoiBounds, roi_width: int, roi_height: int) -> Any:
    _, np, _, _ = _load_analysis_modules()
    y_positions = np.arange(candidate_shape[0])[:, np.newaxis]
    x_positions = np.arange(candidate_shape[1])[np.newaxis, :]
    overlap_x = (x_positions < target_roi.x_stop) & ((x_positions + roi_width) > target_roi.x)
    overlap_y = (y_positions < target_roi.y_stop) & ((y_positions + roi_height) > target_roi.y)
    return overlap_x & overlap_y


def select_background_roi(
    frame: Any,
    target_roi: RoiBounds,
    roi_width: int,
    roi_height: int,
    invalid_floor: float | None = None,
    min_valid_fraction: float = 0.8,
) -> RoiBounds:
    _, np, _, _ = _load_analysis_modules()
    candidate_means, valid_fraction = _window_mean_maps(frame, roi_width, roi_height, invalid_floor)
    filtered = candidate_means.copy()
    filtered[valid_fraction < min_valid_fraction] = np.nan
    filtered[_overlap_mask(filtered.shape, target_roi, roi_width, roi_height)] = np.nan
    if not np.isfinite(filtered).any():
        filtered = candidate_means.copy()
        filtered[valid_fraction <= 0] = np.nan
        filtered[_overlap_mask(filtered.shape, target_roi, roi_width, roi_height)] = np.nan
    if not np.isfinite(filtered).any():
        raise RuntimeError("Unable to auto-select a background ROI because no valid non-overlapping windows were found.")
    y, x = np.unravel_index(np.nanargmin(filtered), filtered.shape)
    return RoiBounds(x=int(x), y=int(y), width=roi_width, height=roi_height)


def select_background_roi_from_cube(
    cube: Any,
    reference_frame_index: int,
    target_roi: RoiBounds,
    roi_width: int,
    roi_height: int,
    invalid_floor: float | None = None,
    min_valid_fraction: float = 0.8,
    min_frame_coverage: float = AUTO_ROI_MIN_FRAME_COVERAGE,
) -> RoiBounds:
    _, np, _, _ = _load_analysis_modules()
    candidate_means, valid_fraction = _window_mean_maps(
        cube[reference_frame_index],
        roi_width,
        roi_height,
        invalid_floor,
    )
    coverage = _window_frame_coverage(cube, roi_width, roi_height, invalid_floor, min_valid_fraction)
    filtered = candidate_means.copy()
    filtered[valid_fraction < min_valid_fraction] = np.nan
    filtered[coverage < min_frame_coverage] = np.nan
    filtered[_overlap_mask(filtered.shape, target_roi, roi_width, roi_height)] = np.nan
    if not np.isfinite(filtered).any():
        return select_background_roi(
            cube[reference_frame_index],
            target_roi,
            roi_width,
            roi_height,
            invalid_floor,
            min_valid_fraction,
        )
    y, x = np.unravel_index(np.nanargmin(filtered), filtered.shape)
    return RoiBounds(x=int(x), y=int(y), width=roi_width, height=roi_height)


def resolve_reference_frame_index(reference_frame: str, frame_stats: list[FrameStatistic]) -> int:
    text = reference_frame.strip().lower()
    if text == "first":
        return 0
    if text == "peak":
        best_index = 0
        best_value = float("-inf")
        for stat in frame_stats:
            if math.isfinite(stat.p99_intensity) and stat.p99_intensity > best_value:
                best_value = stat.p99_intensity
                best_index = stat.frame_index
        return best_index
    try:
        index = int(reference_frame)
    except ValueError as exc:
        raise ValueError("Reference frame must be `first`, `peak`, or an integer frame index.") from exc
    if index < 0:
        raise ValueError("Reference frame index must be non-negative.")
    return index


def _resolve_target_roi(
    cube: Any,
    reference_frame_index: int,
    roi_text: str | None,
    roi_mode: str,
    roi_size_text: str,
    invalid_floor: float | None,
    min_valid_fraction: float,
) -> RoiBounds:
    if roi_text:
        return parse_roi(roi_text)
    if roi_mode == "manual":
        raise ValueError("`--roi` is required when `--roi-mode manual` is used.")
    roi_width, roi_height = parse_roi_size(roi_size_text)
    return select_peak_roi_from_cube(
        cube,
        reference_frame_index,
        roi_width,
        roi_height,
        invalid_floor,
        min_valid_fraction,
    )


def _resolve_background_roi(
    cube: Any,
    reference_frame_index: int,
    target_roi: RoiBounds,
    background_roi_text: str | None,
    background_mode: str,
    invalid_floor: float | None,
    min_valid_fraction: float,
) -> RoiBounds:
    if background_roi_text:
        return parse_roi(background_roi_text)
    if background_mode == "manual":
        raise ValueError("`--background-roi` is required when `--background-mode manual` is used.")
    return select_background_roi_from_cube(
        cube,
        reference_frame_index,
        target_roi,
        target_roi.width,
        target_roi.height,
        invalid_floor,
        min_valid_fraction,
    )


def write_analysis_timeseries_csv(
    output_path: Path,
    frame_times: list[str],
    target_series: Any,
    background_series: Any,
    net_series: Any,
    frame_stats: list[FrameStatistic],
) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
                "frame_index",
                "timestamp_utc",
                "target_mean_intensity",
                "background_mean_intensity",
                "net_mean_intensity",
                "frame_mean_intensity",
                "frame_p99_intensity",
                "valid_fraction",
            ]
        )
        for frame_index, target_value in enumerate(target_series):
            stat = frame_stats[frame_index]
            writer.writerow(
                [
                    frame_index,
                    frame_times[frame_index],
                    _format_float(float(target_value)),
                    _format_float(float(background_series[frame_index])),
                    _format_float(float(net_series[frame_index])),
                    _format_float(stat.mean_intensity),
                    _format_float(stat.p99_intensity),
                    _format_float(stat.valid_fraction),
                ]
            )


def _robust_baseline_and_sigma(series: Any) -> tuple[float, float]:
    _, np, _, _ = _load_analysis_modules()
    finite = series[np.isfinite(series)]
    if finite.size == 0:
        return float("nan"), float("nan")
    baseline = float(np.median(finite))
    mad = float(np.median(np.abs(finite - baseline)))
    return baseline, 1.4826 * mad


def detect_events(
    target_series: Any,
    background_series: Any,
    net_series: Any,
    frame_times: list[str],
    obsid: str,
    obs_dir: str,
    channel: str,
    roi: RoiBounds,
    sigma_threshold: float,
    min_peak_delta: float,
    min_duration_frames: int,
) -> tuple[list[DetectedEvent], float, float, float]:
    _, np, _, _ = _load_analysis_modules()
    baseline, sigma_mad = _robust_baseline_and_sigma(net_series)
    threshold = baseline + max(sigma_threshold * sigma_mad, min_peak_delta)

    events: list[DetectedEvent] = []
    start_index: int | None = None
    for frame_index, value in enumerate(net_series):
        is_active = np.isfinite(value) and value >= threshold
        if is_active and start_index is None:
            start_index = frame_index
            continue
        if is_active:
            continue
        if start_index is None:
            continue
        _append_detected_event(
            events,
            start_index,
            frame_index - 1,
            target_series,
            background_series,
            net_series,
            frame_times,
            obsid,
            obs_dir,
            channel,
            roi,
            baseline,
            sigma_mad,
            threshold,
            min_duration_frames,
        )
        start_index = None

    if start_index is not None:
        _append_detected_event(
            events,
            start_index,
            len(net_series) - 1,
            target_series,
            background_series,
            net_series,
            frame_times,
            obsid,
            obs_dir,
            channel,
            roi,
            baseline,
            sigma_mad,
            threshold,
            min_duration_frames,
        )

    return events, baseline, sigma_mad, threshold


def _append_detected_event(
    events: list[DetectedEvent],
    start_frame: int,
    end_frame: int,
    target_series: Any,
    background_series: Any,
    net_series: Any,
    frame_times: list[str],
    obsid: str,
    obs_dir: str,
    channel: str,
    roi: RoiBounds,
    baseline: float,
    sigma_mad: float,
    threshold: float,
    min_duration_frames: int,
) -> None:
    _, np, _, _ = _load_analysis_modules()
    duration_frames = end_frame - start_frame + 1
    if duration_frames < min_duration_frames:
        return
    segment = net_series[start_frame : end_frame + 1]
    peak_offset = int(np.nanargmax(segment))
    peak_frame = start_frame + peak_offset
    event = DetectedEvent(
        event_id=len(events) + 1,
        obsid=obsid,
        obs_dir=obs_dir,
        channel=channel,
        start_frame=start_frame,
        end_frame=end_frame,
        peak_frame=peak_frame,
        duration_frames=duration_frames,
        start_timestamp_utc=frame_times[start_frame],
        end_timestamp_utc=frame_times[end_frame],
        peak_timestamp_utc=frame_times[peak_frame],
        peak_intensity=float(net_series[peak_frame]),
        target_peak_intensity=float(target_series[peak_frame]),
        background_level=float(np.nanmedian(background_series[start_frame : end_frame + 1])),
        background_at_peak=float(background_series[peak_frame]),
        baseline_intensity=baseline,
        sigma_mad=sigma_mad,
        threshold_intensity=threshold,
        roi_x=roi.x,
        roi_y=roi.y,
        roi_width=roi.width,
        roi_height=roi.height,
    )
    events.append(event)


def write_event_catalog_csv(output_path: Path, events: list[DetectedEvent]) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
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
            ]
        )
        for event in events:
            writer.writerow(
                [
                    event.event_id,
                    event.obsid,
                    event.obs_dir,
                    event.channel,
                    event.start_frame,
                    event.end_frame,
                    event.peak_frame,
                    event.duration_frames,
                    event.start_timestamp_utc,
                    event.end_timestamp_utc,
                    event.peak_timestamp_utc,
                    _format_float(event.peak_intensity),
                    _format_float(event.target_peak_intensity),
                    _format_float(event.background_level),
                    _format_float(event.background_at_peak),
                    _format_float(event.baseline_intensity),
                    _format_float(event.sigma_mad),
                    _format_float(event.threshold_intensity),
                    event.roi_x,
                    event.roi_y,
                    event.roi_width,
                    event.roi_height,
                ]
            )


def _first_nonempty(values: list[str]) -> str:
    for value in values:
        if value:
            return value
    return ""


def _last_nonempty(values: list[str]) -> str:
    for value in reversed(values):
        if value:
            return value
    return ""


def _finite_median(values: list[float]) -> float:
    finite = [value for value in values if math.isfinite(value)]
    if not finite:
        return float("nan")
    return float(statistics.median(finite))


def _finite_max(values: list[float]) -> float:
    finite = [value for value in values if math.isfinite(value)]
    if not finite:
        return float("nan")
    return max(finite)


def _peak_frame(series: Any) -> tuple[int, float]:
    peak_index = -1
    peak_value = float("nan")
    for index, value in enumerate(series):
        value_float = float(value)
        if not math.isfinite(value_float):
            continue
        if peak_index < 0 or value_float > peak_value:
            peak_index = index
            peak_value = value_float
    return peak_index, peak_value


def build_analysis_summary(
    *,
    obsid: str,
    obs_dir: str,
    channel: str,
    frame_shape: tuple[int, int],
    frame_times: list[str],
    frame_stats: list[FrameStatistic],
    reference_frame_index: int,
    target_roi: RoiBounds,
    background_roi: RoiBounds,
    target_series: Any,
    background_series: Any,
    net_series: Any,
    baseline: float,
    sigma_mad: float,
    threshold: float,
    event_count: int,
) -> SjiAnalysisSummary:
    height, width = frame_shape
    valid_fractions = [float(stat.valid_fraction) for stat in frame_stats]
    missing_frame_count = sum(1 for fraction in valid_fractions if not math.isfinite(fraction) or fraction <= 0.0)
    peak_net_frame, peak_net_intensity = _peak_frame(net_series)
    target_peak_intensity = float("nan")
    background_at_peak = float("nan")
    peak_timestamp_utc = ""
    if peak_net_frame >= 0:
        target_peak_intensity = float(target_series[peak_net_frame])
        background_at_peak = float(background_series[peak_net_frame])
        if peak_net_frame < len(frame_times):
            peak_timestamp_utc = frame_times[peak_net_frame]

    return SjiAnalysisSummary(
        obsid=obsid,
        obs_dir=obs_dir,
        channel=channel,
        frame_count=len(frame_stats),
        frame_height=height,
        frame_width=width,
        start_timestamp_utc=_first_nonempty(frame_times),
        end_timestamp_utc=_last_nonempty(frame_times),
        reference_frame_index=reference_frame_index,
        target_roi_x=target_roi.x,
        target_roi_y=target_roi.y,
        target_roi_width=target_roi.width,
        target_roi_height=target_roi.height,
        background_roi_x=background_roi.x,
        background_roi_y=background_roi.y,
        background_roi_width=background_roi.width,
        background_roi_height=background_roi.height,
        baseline_intensity=baseline,
        sigma_mad=sigma_mad,
        threshold_intensity=threshold,
        event_count=event_count,
        valid_frame_count=len(frame_stats) - missing_frame_count,
        missing_frame_count=missing_frame_count,
        min_valid_fraction=min(valid_fractions) if valid_fractions else float("nan"),
        median_valid_fraction=_finite_median(valid_fractions),
        max_frame_p99_intensity=_finite_max([float(stat.p99_intensity) for stat in frame_stats]),
        peak_net_frame=peak_net_frame,
        peak_timestamp_utc=peak_timestamp_utc,
        peak_net_intensity=peak_net_intensity,
        target_peak_intensity=target_peak_intensity,
        background_at_peak=background_at_peak,
        median_target_intensity=_finite_median([float(value) for value in target_series]),
        median_background_intensity=_finite_median([float(value) for value in background_series]),
    )


def write_analysis_summary_csv(output_path: Path, summary: SjiAnalysisSummary) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.writer(handle)
        writer.writerow(
            [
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
            ]
        )
        writer.writerow(
            [
                summary.obsid,
                summary.obs_dir,
                summary.channel,
                summary.frame_count,
                summary.frame_height,
                summary.frame_width,
                summary.start_timestamp_utc,
                summary.end_timestamp_utc,
                summary.reference_frame_index,
                summary.target_roi_x,
                summary.target_roi_y,
                summary.target_roi_width,
                summary.target_roi_height,
                summary.background_roi_x,
                summary.background_roi_y,
                summary.background_roi_width,
                summary.background_roi_height,
                _format_float(summary.baseline_intensity),
                _format_float(summary.sigma_mad),
                _format_float(summary.threshold_intensity),
                summary.event_count,
                summary.valid_frame_count,
                summary.missing_frame_count,
                _format_float(summary.min_valid_fraction),
                _format_float(summary.median_valid_fraction),
                _format_float(summary.max_frame_p99_intensity),
                summary.peak_net_frame,
                summary.peak_timestamp_utc,
                _format_float(summary.peak_net_intensity),
                _format_float(summary.target_peak_intensity),
                _format_float(summary.background_at_peak),
                _format_float(summary.median_target_intensity),
                _format_float(summary.median_background_intensity),
            ]
        )


def save_analysis_figure(
    output_path: Path,
    cube: Any,
    target_roi: RoiBounds,
    background_roi: RoiBounds,
    reference_frame_index: int,
    target_series: Any,
    background_series: Any,
    net_series: Any,
    frame_stats: list[FrameStatistic],
    frame_times: list[str],
    baseline: float,
    threshold: float,
    events: list[DetectedEvent],
    title: str,
    invalid_floor: float | None = None,
) -> None:
    _, np, plt, Rectangle = _load_analysis_modules()
    display_frame = _mask_invalid_values(np, cube[reference_frame_index], invalid_floor)
    vmin, vmax = _intensity_limits(np, display_frame)

    figure, axes = plt.subplots(1, 3, figsize=(18, 5.5), constrained_layout=True)
    image_ax, series_ax, stats_ax = axes

    image = image_ax.imshow(display_frame, origin="lower", cmap="magma", vmin=vmin, vmax=vmax)
    image_ax.add_patch(
        Rectangle(
            (target_roi.x, target_roi.y),
            target_roi.width,
            target_roi.height,
            fill=False,
            edgecolor="cyan",
            linewidth=1.7,
            label="Target ROI",
        )
    )
    image_ax.add_patch(
        Rectangle(
            (background_roi.x, background_roi.y),
            background_roi.width,
            background_roi.height,
            fill=False,
            edgecolor="#7ae582",
            linewidth=1.7,
            label="Background ROI",
        )
    )
    image_ax.set_title(f"{title}\nReference Frame {reference_frame_index}")
    image_ax.set_xlabel("X [pixel]")
    image_ax.set_ylabel("Y [pixel]")
    image_ax.legend(loc="upper right")
    figure.colorbar(image, ax=image_ax, fraction=0.046, pad=0.04, label="DN")

    x_values = list(range(len(target_series)))
    series_ax.plot(x_values, target_series, color="#d1495b", linewidth=1.6, label="Target ROI")
    series_ax.plot(x_values, background_series, color="#2b59c3", linewidth=1.4, label="Background ROI")
    series_ax.plot(x_values, net_series, color="#222222", linewidth=1.8, label="Target - Background")
    if math.isfinite(baseline):
        series_ax.axhline(baseline, color="#777777", linestyle=":", linewidth=1.2, label="Baseline")
    if math.isfinite(threshold):
        series_ax.axhline(threshold, color="#ff8c42", linestyle="--", linewidth=1.2, label="Threshold")
    for event in events:
        series_ax.axvspan(event.start_frame, event.end_frame, color="#ffd166", alpha=0.18)
    series_ax.set_title("ROI Light Curves and Event Threshold")
    series_ax.set_xlabel("Frame Index")
    series_ax.set_ylabel("Mean Intensity")
    if any(frame_times):
        tick_positions = [0, len(frame_times) // 2, len(frame_times) - 1]
        tick_labels = [frame_times[position] for position in tick_positions]
        series_ax.set_xticks(tick_positions, tick_labels, rotation=20, ha="right")
    series_ax.legend(loc="best")

    p99_values = [stat.p99_intensity for stat in frame_stats]
    valid_fraction_values = [stat.valid_fraction for stat in frame_stats]
    stats_ax.plot(x_values, p99_values, color="#6c757d", linewidth=1.6, label="Frame P99")
    stats_ax.set_title("Frame Statistics")
    stats_ax.set_xlabel("Frame Index")
    stats_ax.set_ylabel("P99 Intensity")
    quality_ax = stats_ax.twinx()
    quality_ax.plot(x_values, valid_fraction_values, color="#2a9d8f", linewidth=1.4, label="Valid Fraction")
    quality_ax.set_ylabel("Valid Fraction")
    quality_ax.set_ylim(0.0, 1.05)
    stats_ax.legend(loc="upper left")
    quality_ax.legend(loc="upper right")

    output_path.parent.mkdir(parents=True, exist_ok=True)
    figure.savefig(output_path, dpi=160)
    plt.close(figure)


def generate_sji_analysis_outputs(
    input_path: Path,
    roi_text: str | None,
    roi_mode: str,
    roi_size_text: str,
    background_roi_text: str | None,
    background_mode: str,
    reference_frame: str,
    invalid_floor: float | None,
    min_valid_fraction: float,
    sigma_threshold: float,
    min_peak_delta: float,
    min_duration_frames: int,
    figure_path: Path,
    timeseries_path: Path,
    frame_stats_path: Path,
    events_path: Path,
    summary_path: Path,
    title: str | None = None,
) -> SjiAnalysisResult:
    if not 0.0 < min_valid_fraction <= 1.0:
        raise ValueError("Minimum valid fraction must be in the interval (0, 1].")
    if min_duration_frames <= 0:
        raise ValueError("Minimum event duration must be at least 1 frame.")
    if sigma_threshold < 0:
        raise ValueError("Sigma threshold must be non-negative.")
    if min_peak_delta < 0:
        raise ValueError("Minimum peak delta must be non-negative.")

    cube, primary_header, header = load_sji_cube(input_path)
    frame_count, height, width = cube.shape
    frame_times = infer_frame_times(primary_header, header, frame_count)
    frame_stats = compute_frame_statistics(cube, frame_times, invalid_floor)
    reference_frame_index = resolve_reference_frame_index(reference_frame, frame_stats)
    if not 0 <= reference_frame_index < frame_count:
        raise RuntimeError(f"Reference frame {reference_frame_index} is out of range for {frame_count} frame(s).")

    target_roi = _resolve_target_roi(
        cube,
        reference_frame_index,
        roi_text,
        roi_mode,
        roi_size_text,
        invalid_floor,
        min_valid_fraction,
    )
    _validate_roi_bounds(target_roi, width, height)

    background_roi = _resolve_background_roi(
        cube,
        reference_frame_index,
        target_roi,
        background_roi_text,
        background_mode,
        invalid_floor,
        min_valid_fraction,
    )
    _validate_roi_bounds(background_roi, width, height)

    target_series = extract_roi_mean_series(cube, target_roi, invalid_floor)
    background_series = extract_roi_mean_series(cube, background_roi, invalid_floor)
    net_series = target_series - background_series

    obsid = _header_value(primary_header, header, keys=OBS_ID_KEYS, default=infer_obsid_from_name(input_path))
    obs_dir = infer_obs_dir_from_name(input_path)
    channel = infer_channel_from_name(input_path) or _header_value(primary_header, header, keys=CHANNEL_KEYS)
    events, baseline, sigma_mad, threshold = detect_events(
        target_series=target_series,
        background_series=background_series,
        net_series=net_series,
        frame_times=frame_times,
        obsid=obsid,
        obs_dir=obs_dir,
        channel=channel,
        roi=target_roi,
        sigma_threshold=sigma_threshold,
        min_peak_delta=min_peak_delta,
        min_duration_frames=min_duration_frames,
    )

    write_analysis_timeseries_csv(timeseries_path, frame_times, target_series, background_series, net_series, frame_stats)
    write_frame_statistics_csv(frame_stats_path, frame_stats)
    write_event_catalog_csv(events_path, events)
    write_analysis_summary_csv(
        summary_path,
        build_analysis_summary(
            obsid=obsid,
            obs_dir=obs_dir,
            channel=channel,
            frame_shape=(height, width),
            frame_times=frame_times,
            frame_stats=frame_stats,
            reference_frame_index=reference_frame_index,
            target_roi=target_roi,
            background_roi=background_roi,
            target_series=target_series,
            background_series=background_series,
            net_series=net_series,
            baseline=baseline,
            sigma_mad=sigma_mad,
            threshold=threshold,
            event_count=len(events),
        ),
    )
    save_analysis_figure(
        output_path=figure_path,
        cube=cube,
        target_roi=target_roi,
        background_roi=background_roi,
        reference_frame_index=reference_frame_index,
        target_series=target_series,
        background_series=background_series,
        net_series=net_series,
        frame_stats=frame_stats,
        frame_times=frame_times,
        baseline=baseline,
        threshold=threshold,
        events=events,
        title=title or input_path.name,
        invalid_floor=invalid_floor,
    )

    return SjiAnalysisResult(
        frame_count=frame_count,
        frame_shape=(height, width),
        reference_frame_index=reference_frame_index,
        target_roi=target_roi,
        background_roi=background_roi,
        event_count=len(events),
        baseline_intensity=baseline,
        sigma_mad=sigma_mad,
        threshold_intensity=threshold,
        figure_path=figure_path,
        timeseries_path=timeseries_path,
        frame_stats_path=frame_stats_path,
        events_path=events_path,
        summary_path=summary_path,
    )
