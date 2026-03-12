from __future__ import annotations

import argparse
from datetime import datetime
from pathlib import Path

from iris_solar_uv_data.layout import init_layout, missing_layout_paths
from iris_solar_uv_data.metadata import build_metadata_index
from iris_solar_uv_data.remote_archive import (
    DEFAULT_ARCHIVE_ROOTS,
    download_observation,
    query_archive,
    write_remote_index_csv,
)


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="iris-uv",
        description="Utilities for IRIS Level 2 SJI-first project setup and metadata indexing.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init-layout", help="Create the default repository layout.")
    init_parser.add_argument("--root", default=".", help="Project root directory.")

    validate_parser = subparsers.add_parser("validate-layout", help="Check that the expected layout exists.")
    validate_parser.add_argument("--root", default=".", help="Project root directory.")

    index_parser = subparsers.add_parser("index-raw", help="Build a CSV metadata index from raw FITS files.")
    index_parser.add_argument("--root", default=".", help="Project root directory.")
    index_parser.add_argument("--raw-root", default="data/raw/iris", help="Directory containing raw IRIS FITS files.")
    index_parser.add_argument(
        "--output",
        default="data/metadata/iris_file_index.csv",
        help="CSV output path for the metadata index.",
    )

    query_parser = subparsers.add_parser(
        "query-archive",
        help="Query the remote IRIS Level 2 archive by date range and save an observation index.",
    )
    query_parser.add_argument("--start-date", required=True, help="Start date in YYYY-MM-DD format.")
    query_parser.add_argument("--end-date", help="End date in YYYY-MM-DD format. Defaults to start date.")
    query_parser.add_argument("--channel", help="Filter to SJI channel such as 1400.")
    query_parser.add_argument(
        "--output",
        default="data/metadata/iris_remote_candidates.csv",
        help="CSV output path for the remote observation index.",
    )

    download_parser = subparsers.add_parser(
        "download-obs",
        help="Download selected Level 2 files for one remote observation directory.",
    )
    download_parser.add_argument(
        "--obs-dir",
        required=True,
        help="Observation directory, for example 20220402_041952_3600260076.",
    )
    download_parser.add_argument(
        "--dest",
        default="data/raw/iris",
        help="Destination root for downloaded files.",
    )
    download_parser.add_argument(
        "--sji-channel",
        action="append",
        default=[],
        help="SJI channel to download. Repeat for multiple channels. If omitted, all SJI files are selected.",
    )
    download_parser.add_argument(
        "--include-raster",
        action="store_true",
        help="Also download the raster tarball when present.",
    )
    download_parser.add_argument(
        "--include-sdo",
        action="store_true",
        help="Also download the SDO context tarball when present.",
    )
    download_parser.add_argument(
        "--overwrite",
        action="store_true",
        help="Overwrite files that already exist locally.",
    )

    return parser


def _resolve(path_text: str) -> Path:
    return Path(path_text).expanduser().resolve()


def cmd_init_layout(root: Path) -> int:
    created = init_layout(root)
    if created:
        print(f"Created {len(created)} path(s).")
        for path in created:
            print(path.relative_to(root))
        return 0
    print("Layout already complete.")
    return 0


def cmd_validate_layout(root: Path) -> int:
    missing = missing_layout_paths(root)
    if missing:
        print("Missing expected paths:")
        for path in missing:
            print(path.relative_to(root))
        return 1
    print("Layout is valid.")
    return 0


def cmd_index_raw(root: Path, raw_root: Path, output_path: Path) -> int:
    indexed_count, files = build_metadata_index(root, raw_root, output_path)
    if indexed_count == 0:
        print(f"No FITS files found under {raw_root.relative_to(root)}.")
        print(f"Wrote empty index to {output_path.relative_to(root)}.")
        return 0

    print(f"Indexed {indexed_count} file(s) from {raw_root.relative_to(root)}.")
    print(f"Metadata table: {output_path.relative_to(root)}")
    print(f"First indexed file: {files[0].relative_to(root)}")
    return 0


def _parse_day(day_text: str):
    return datetime.strptime(day_text, "%Y-%m-%d").date()


def cmd_query_archive(root: Path, start_date: str, end_date: str | None, channel: str | None, output_path: Path) -> int:
    start_day = _parse_day(start_date)
    final_day = _parse_day(end_date) if end_date else start_day
    observations = query_archive(start_day, final_day, DEFAULT_ARCHIVE_ROOTS, channel=channel)
    write_remote_index_csv(output_path, observations)
    print(f"Found {len(observations)} observation(s).")
    print(f"Remote index: {output_path.relative_to(root)}")
    if observations:
        first = observations[0]
        print(f"First observation: {first.obs_dir} channels={first.available_sji_channels}")
    return 0


def cmd_download_obs(
    root: Path,
    obs_dir: str,
    destination_root: Path,
    sji_channels: list[str],
    include_raster: bool,
    include_sdo: bool,
    overwrite: bool,
) -> int:
    target_dir, downloaded = download_observation(
        obs_dir=obs_dir,
        destination_root=destination_root,
        archive_roots=DEFAULT_ARCHIVE_ROOTS,
        sji_channels=sji_channels,
        include_raster=include_raster,
        include_sdo=include_sdo,
        overwrite=overwrite,
    )
    print(f"Downloaded {len(downloaded)} file(s) to {target_dir.relative_to(root)}.")
    print(f"First file: {Path(downloaded[0]).relative_to(root)}")
    return 0


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    root = _resolve(args.root)

    if args.command == "init-layout":
        return cmd_init_layout(root)
    if args.command == "validate-layout":
        return cmd_validate_layout(root)
    if args.command == "index-raw":
        raw_root = _resolve(str(root / args.raw_root))
        output_path = _resolve(str(root / args.output))
        return cmd_index_raw(root, raw_root, output_path)
    if args.command == "query-archive":
        output_path = _resolve(str(root / args.output))
        return cmd_query_archive(root, args.start_date, args.end_date, args.channel, output_path)
    if args.command == "download-obs":
        destination_root = _resolve(str(root / args.dest))
        return cmd_download_obs(
            root,
            args.obs_dir,
            destination_root,
            args.sji_channel,
            args.include_raster,
            args.include_sdo,
            args.overwrite,
        )

    parser.error("Unknown command.")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
