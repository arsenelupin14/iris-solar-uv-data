from __future__ import annotations

import csv
from dataclasses import dataclass
from datetime import datetime, timedelta
from pathlib import Path
from typing import Any


TIME_START_KEYS = ("STARTOBS", "DATE_OBS", "DATE-BEG", "TSTART")
CADENCE_KEYS = ("CADEX_AV", "CADPL_AV", "CDELT3", "TIMEDEL")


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


@dataclass(slots=True)
class QuicklookResult:
    frame_count: int
    figure_path: Path
    series_path: Path
    frame_shape: tuple[int, int]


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


def _load_analysis_modules():
    try:
        from astropy.io import fits
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "astropy is required for SJI quicklook generation. Install dependencies with "
            "`pip install -e .[analysis]`."
        ) from exc

    try:
        import numpy as np
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "numpy is required for SJI quicklook generation. Install dependencies with "
            "`pip install -e .[analysis]`."
        ) from exc

    try:
        import matplotlib

        matplotlib.use("Agg")
        import matplotlib.pyplot as plt
        from matplotlib.patches import Rectangle
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "matplotlib is required for quicklook plotting. Install dependencies with "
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


def extract_roi_mean_series(cube: Any, roi: RoiBounds) -> Any:
    _, np, _, _ = _load_analysis_modules()
    frame_count, height, width = cube.shape
    if roi.x_stop > width or roi.y_stop > height:
        raise RuntimeError(
            f"ROI {roi.x},{roi.y},{roi.width},{roi.height} exceeds frame bounds {width}x{height}."
        )
    roi_cube = cube[:, roi.y : roi.y_stop, roi.x : roi.x_stop]
    return np.nanmean(roi_cube, axis=(1, 2))


def _intensity_limits(np: Any, frame: Any) -> tuple[float, float]:
    vmin = float(np.nanpercentile(frame, 1))
    vmax = float(np.nanpercentile(frame, 99))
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
            writer.writerow([index, frame_times[index], float(intensity)])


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
