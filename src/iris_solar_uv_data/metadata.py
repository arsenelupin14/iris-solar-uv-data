from __future__ import annotations

import csv
import re
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any


INDEX_COLUMNS = (
    "obsid",
    "obs_dir",
    "product_type",
    "channel_or_window",
    "instrument",
    "obs_desc",
    "start_time",
    "end_time",
    "exposure_s",
    "cadence_s",
    "solar_x_arcsec",
    "solar_y_arcsec",
    "pixel_scale_x_arcsec",
    "pixel_scale_y_arcsec",
    "shape",
    "file_size_bytes",
    "path",
)

TIME_START_KEYS = ("STARTOBS", "DATE_OBS", "DATE-BEG", "TSTART")
TIME_END_KEYS = ("ENDOBS", "DATE_END", "DATE-END", "TEND")
EXPOSURE_KEYS = ("EXPTIME", "EXPMIN")
CADENCE_KEYS = ("CADEX_AV", "CADPL_AV", "CDELT3", "TIMEDEL")
SOLAR_X_KEYS = ("XCEN", "CRVAL1")
SOLAR_Y_KEYS = ("YCEN", "CRVAL2")
PIXEL_SCALE_X_KEYS = ("CDELT1", "XSCALE")
PIXEL_SCALE_Y_KEYS = ("CDELT2", "YSCALE")
OBS_ID_KEYS = ("OBSID", "OBS_ID")

OBS_DIR_PATTERN = re.compile(r"iris_l2_(\d{8}_\d{6}_\d+)_", re.IGNORECASE)
OBS_ID_PATTERN = re.compile(r"iris_l2_\d{8}_\d{6}_(\d+)_", re.IGNORECASE)
SJI_CHANNEL_PATTERN = re.compile(r"_SJI_(\d+)", re.IGNORECASE)


@dataclass(slots=True)
class MetadataRecord:
    obsid: str
    obs_dir: str
    product_type: str
    channel_or_window: str
    instrument: str
    obs_desc: str
    start_time: str
    end_time: str
    exposure_s: str
    cadence_s: str
    solar_x_arcsec: str
    solar_y_arcsec: str
    pixel_scale_x_arcsec: str
    pixel_scale_y_arcsec: str
    shape: str
    file_size_bytes: str
    path: str


def _header_value(header: Any, keys: tuple[str, ...], default: str = "") -> str:
    for key in keys:
        value = header.get(key)
        if value is None:
            continue
        return str(value).strip()
    return default


def _load_fits_module():
    try:
        from astropy.io import fits
    except ModuleNotFoundError as exc:
        raise RuntimeError(
            "astropy is required to read IRIS FITS headers. Install it with "
            "`pip install -e .[analysis]` or add astropy to your environment."
        ) from exc
    return fits


def find_iris_files(raw_root: Path) -> list[Path]:
    patterns = ("*.fits", "*.fits.gz")
    files: list[Path] = []
    for pattern in patterns:
        files.extend(raw_root.rglob(pattern))
    return sorted(path for path in files if path.is_file())


def infer_obs_dir_from_name(path: Path) -> str:
    match = OBS_DIR_PATTERN.search(path.name)
    if match:
        return match.group(1)
    parent_name = path.parent.name
    if re.fullmatch(r"\d{8}_\d{6}_\d+", parent_name):
        return parent_name
    return ""


def infer_obsid_from_name(path: Path) -> str:
    obs_dir = infer_obs_dir_from_name(path)
    if obs_dir:
        return obs_dir.rsplit("_", 1)[-1]
    match = OBS_ID_PATTERN.search(path.name)
    if match:
        return match.group(1)
    return path.parent.name if path.parent.name else ""


def infer_product_type(path: Path) -> str:
    upper_name = path.name.upper()
    if "_SJI_" in upper_name:
        return "SJI"
    return "SPEC"


def infer_channel_from_name(path: Path) -> str:
    match = SJI_CHANNEL_PATTERN.search(path.name)
    if match:
        return match.group(1)
    return ""


def _shape_from_hdul(hdul: Any) -> str:
    for hdu in hdul:
        data = getattr(hdu, "data", None)
        if data is None or not hasattr(data, "shape"):
            continue
        return "x".join(str(axis) for axis in data.shape)
    return ""


def _spectral_windows_from_hdul(hdul: Any) -> str:
    windows: list[str] = []
    for hdu in hdul[1:]:
        extname = str(hdu.header.get("EXTNAME", "")).strip()
        if extname and extname not in {"", "PRIMARY"} and extname not in windows:
            windows.append(extname)
    return "|".join(windows)


def extract_metadata_record(path: Path, project_root: Path) -> MetadataRecord:
    fits = _load_fits_module()
    with fits.open(path, memmap=False) as hdul:
        header = hdul[0].header
        product_type = infer_product_type(path)
        channel_or_window = infer_channel_from_name(path)
        if product_type == "SPEC":
            channel_or_window = _spectral_windows_from_hdul(hdul)
        if product_type == "SJI" and not channel_or_window:
            channel_or_window = _header_value(header, ("TDESC1", "TWAVE1"))

        record = MetadataRecord(
            obsid=_header_value(header, OBS_ID_KEYS, infer_obsid_from_name(path)),
            obs_dir=infer_obs_dir_from_name(path),
            product_type=product_type,
            channel_or_window=channel_or_window,
            instrument=_header_value(header, ("INSTRUME", "TELESCOP")),
            obs_desc=_header_value(header, ("OBS_DESC",)),
            start_time=_header_value(header, TIME_START_KEYS),
            end_time=_header_value(header, TIME_END_KEYS),
            exposure_s=_header_value(header, EXPOSURE_KEYS),
            cadence_s=_header_value(header, CADENCE_KEYS),
            solar_x_arcsec=_header_value(header, SOLAR_X_KEYS),
            solar_y_arcsec=_header_value(header, SOLAR_Y_KEYS),
            pixel_scale_x_arcsec=_header_value(header, PIXEL_SCALE_X_KEYS),
            pixel_scale_y_arcsec=_header_value(header, PIXEL_SCALE_Y_KEYS),
            shape=_shape_from_hdul(hdul),
            file_size_bytes=str(path.stat().st_size),
            path=str(path.relative_to(project_root)),
        )
    return record


def write_index_csv(output_path: Path, records: list[MetadataRecord]) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=INDEX_COLUMNS)
        writer.writeheader()
        for record in records:
            writer.writerow(asdict(record))


def build_metadata_index(project_root: Path, raw_root: Path, output_path: Path) -> tuple[int, list[Path]]:
    files = find_iris_files(raw_root)
    if not files:
        write_index_csv(output_path, [])
        return 0, []

    records = [extract_metadata_record(path, project_root) for path in files]
    write_index_csv(output_path, records)
    return len(records), files
