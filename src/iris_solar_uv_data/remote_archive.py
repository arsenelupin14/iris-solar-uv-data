from __future__ import annotations

import csv
import shutil
from dataclasses import asdict, dataclass
from datetime import date, datetime, timedelta
from html.parser import HTMLParser
from pathlib import Path
from typing import Iterable
from urllib.error import HTTPError, URLError
from urllib.parse import urljoin
from urllib.request import urlopen


DEFAULT_ARCHIVE_ROOTS = (
    "https://www.lmsal.com/solarsoft/irisa/data/level2_compressed/",
    "http://www.lmsal.com/solarsoft/irisa/data/level2_compressed/",
    "https://umbra.nascom.nasa.gov/iris/iris_data/level2_compressed/",
)

REMOTE_INDEX_COLUMNS = (
    "obs_dir",
    "obsid",
    "start_utc",
    "date",
    "available_sji_channels",
    "has_raster",
    "has_sdo_context",
    "file_count",
    "archive_root",
    "obs_url",
)


class DirectoryIndexParser(HTMLParser):
    def __init__(self) -> None:
        super().__init__()
        self.hrefs: list[str] = []

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        if tag.lower() != "a":
            return
        for key, value in attrs:
            if key.lower() == "href" and value:
                self.hrefs.append(value)


@dataclass(slots=True)
class RemoteObservation:
    obs_dir: str
    obsid: str
    start_utc: str
    date: str
    available_sji_channels: str
    has_raster: str
    has_sdo_context: str
    file_count: str
    archive_root: str
    obs_url: str


def _fetch_text(url: str, timeout: int = 30) -> str:
    with urlopen(url, timeout=timeout) as response:
        return response.read().decode("utf-8", errors="replace")


def fetch_text_with_fallback(urls: Iterable[str], timeout: int = 30) -> tuple[str, str]:
    last_error: Exception | None = None
    for url in urls:
        try:
            return _fetch_text(url, timeout=timeout), url
        except (HTTPError, URLError, TimeoutError) as exc:
            last_error = exc
            continue
    if last_error is None:
        raise RuntimeError("No URLs were provided.")
    raise RuntimeError(f"Unable to fetch remote archive listing: {last_error}") from last_error


def parse_directory_index(html_text: str) -> list[str]:
    parser = DirectoryIndexParser()
    parser.feed(html_text)
    seen: set[str] = set()
    cleaned: list[str] = []
    for href in parser.hrefs:
        if href in {"../", "/"} or href.startswith("?"):
            continue
        if href not in seen:
            cleaned.append(href)
            seen.add(href)
    return cleaned


def _date_range(start: date, end: date) -> Iterable[date]:
    current = start
    while current <= end:
        yield current
        current += timedelta(days=1)


def _day_relpath(day: date) -> str:
    return f"{day:%Y/%m/%d}/"


def _obs_dir_url(archive_root: str, obs_dir: str) -> str:
    stamp = obs_dir[:8]
    day = datetime.strptime(stamp, "%Y%m%d").date()
    return urljoin(archive_root, _day_relpath(day) + f"{obs_dir}/")


def _infer_obsid(obs_dir: str) -> str:
    parts = obs_dir.split("_")
    return parts[-1] if parts else ""


def _infer_start_utc(obs_dir: str) -> str:
    parts = obs_dir.split("_")
    if len(parts) < 2:
        return ""
    try:
        timestamp = datetime.strptime("_".join(parts[:2]), "%Y%m%d_%H%M%S")
    except ValueError:
        return ""
    return timestamp.isoformat() + "Z"


def _filter_obs_dirs(entries: list[str]) -> list[str]:
    return sorted(
        entry.rstrip("/")
        for entry in entries
        if entry.endswith("/") and entry[:8].isdigit() and len(entry.rstrip("/").split("_")) >= 3
    )


def _filter_files(entries: list[str]) -> list[str]:
    return sorted(entry for entry in entries if entry.lower().startswith("iris_l2_"))


def list_day_observation_dirs(day: date, archive_roots: Iterable[str]) -> tuple[list[str], str]:
    urls = [urljoin(root, _day_relpath(day)) for root in archive_roots]
    html_text, resolved_url = fetch_text_with_fallback(urls)
    archive_root = resolved_url.rsplit(_day_relpath(day), 1)[0]
    return _filter_obs_dirs(parse_directory_index(html_text)), archive_root


def list_observation_files(obs_dir: str, archive_roots: Iterable[str]) -> tuple[list[str], str]:
    urls = [_obs_dir_url(root, obs_dir) for root in archive_roots]
    html_text, resolved_url = fetch_text_with_fallback(urls)
    return _filter_files(parse_directory_index(html_text)), resolved_url


def summarize_remote_observation(obs_dir: str, archive_roots: Iterable[str]) -> RemoteObservation:
    files, obs_url = list_observation_files(obs_dir, archive_roots)
    sji_channels = sorted(
        {
            filename.split("_SJI_", 1)[1].split("_", 1)[0]
            for filename in files
            if "_SJI_" in filename
        }
    )
    has_raster = any(filename.endswith("_raster.tar.gz") for filename in files)
    has_sdo_context = any(filename.endswith("_SDO.tar.gz") for filename in files)
    archive_root = obs_url.split(obs_dir, 1)[0]
    return RemoteObservation(
        obs_dir=obs_dir,
        obsid=_infer_obsid(obs_dir),
        start_utc=_infer_start_utc(obs_dir),
        date=obs_dir[:8],
        available_sji_channels="|".join(sji_channels),
        has_raster=str(has_raster).lower(),
        has_sdo_context=str(has_sdo_context).lower(),
        file_count=str(len(files)),
        archive_root=archive_root,
        obs_url=obs_url,
    )


def query_archive(
    start_day: date,
    end_day: date,
    archive_roots: Iterable[str],
    channel: str | None = None,
) -> list[RemoteObservation]:
    observations: list[RemoteObservation] = []
    for day in _date_range(start_day, end_day):
        try:
            obs_dirs, resolved_root = list_day_observation_dirs(day, archive_roots)
        except RuntimeError:
            continue
        roots_for_obs = (resolved_root, *archive_roots)
        for obs_dir in obs_dirs:
            summary = summarize_remote_observation(obs_dir, roots_for_obs)
            if channel and channel not in summary.available_sji_channels.split("|"):
                continue
            observations.append(summary)
    return observations


def write_remote_index_csv(output_path: Path, observations: list[RemoteObservation]) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=REMOTE_INDEX_COLUMNS)
        writer.writeheader()
        for observation in observations:
            writer.writerow(asdict(observation))


def _selected_files(
    filenames: list[str],
    sji_channels: list[str],
    include_raster: bool,
    include_sdo: bool,
) -> list[str]:
    selected: list[str] = []
    for filename in filenames:
        is_sji = "_SJI_" in filename
        if is_sji:
            if not sji_channels:
                selected.append(filename)
                continue
            channel = filename.split("_SJI_", 1)[1].split("_", 1)[0]
            if channel in sji_channels:
                selected.append(filename)
            continue
        if include_raster and filename.endswith("_raster.tar.gz"):
            selected.append(filename)
            continue
        if include_sdo and filename.endswith("_SDO.tar.gz"):
            selected.append(filename)
    return selected


def _download_file(url: str, destination: Path, overwrite: bool = False, timeout: int = 60) -> None:
    if destination.exists() and not overwrite:
        return
    destination.parent.mkdir(parents=True, exist_ok=True)
    with urlopen(url, timeout=timeout) as response, destination.open("wb") as handle:
        shutil.copyfileobj(response, handle)


def download_observation(
    obs_dir: str,
    destination_root: Path,
    archive_roots: Iterable[str],
    sji_channels: list[str],
    include_raster: bool,
    include_sdo: bool,
    overwrite: bool = False,
) -> tuple[Path, list[str]]:
    filenames, obs_url = list_observation_files(obs_dir, archive_roots)
    selected = _selected_files(filenames, sji_channels, include_raster, include_sdo)
    if not selected:
        raise RuntimeError(
            f"No files matched the requested selection for {obs_dir}. "
            "Adjust --sji-channel/--include-raster/--include-sdo."
        )

    obsid = _infer_obsid(obs_dir)
    target_dir = destination_root / obsid
    downloaded: list[str] = []
    for filename in selected:
        source_url = urljoin(obs_url, filename)
        target_path = target_dir / filename
        _download_file(source_url, target_path, overwrite=overwrite)
        downloaded.append(str(target_path))
    return target_dir, downloaded
