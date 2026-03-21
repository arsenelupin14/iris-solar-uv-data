from __future__ import annotations

import argparse
import sys
from datetime import datetime
from pathlib import Path

from iris_solar_uv_data.comparisons import compare_sji_analysis_summaries
from iris_solar_uv_data.pair_audits import run_sji_obs_pair_roi_audit
from iris_solar_uv_data.layout import init_layout, missing_layout_paths
from iris_solar_uv_data.metadata import build_metadata_index
from iris_solar_uv_data.catalogs import merge_event_catalogs
from iris_solar_uv_data.remote_archive import (
    DEFAULT_ARCHIVE_ROOTS,
    RemoteArchiveError,
    download_observation,
    query_archive,
    write_remote_index_csv,
)
from iris_solar_uv_data.sji import generate_sji_analysis_outputs, generate_sji_quicklook_outputs, parse_roi


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="iris-uv",
        description="Utilities for IRIS Level 2 SJI-first project setup and metadata indexing.",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    init_parser = subparsers.add_parser("init-layout", help="Create the default repository layout.")
    _add_root_argument(init_parser)

    validate_parser = subparsers.add_parser("validate-layout", help="Check that the expected layout exists.")
    _add_root_argument(validate_parser)

    index_parser = subparsers.add_parser("index-raw", help="Build a CSV metadata index from raw FITS files.")
    _add_root_argument(index_parser)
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
    _add_root_argument(query_parser)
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
    _add_root_argument(download_parser)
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

    merge_parser = subparsers.add_parser(
        "merge-event-catalogs",
        help="Merge per-OBS SJI event catalogs into one first-pass multi-OBS table.",
    )
    _add_root_argument(merge_parser)
    merge_parser.add_argument(
        "--catalog-root",
        default="data/derived/catalogs",
        help="Directory containing per-OBS event catalog CSV files.",
    )
    merge_parser.add_argument(
        "--pattern",
        default="sji_event_candidates_20*.csv",
        help="Glob pattern used to find per-OBS event catalog CSV files.",
    )
    merge_parser.add_argument(
        "--output",
        default="data/derived/catalogs/sji_event_candidates_merged_v0.csv",
        help="CSV output path for the merged multi-OBS event table.",
    )

    quicklook_parser = subparsers.add_parser(
        "sji-quicklook",
        help="Generate a first-frame quicklook figure and ROI mean-intensity time series from one SJI FITS file.",
    )
    _add_root_argument(quicklook_parser)
    quicklook_parser.add_argument(
        "--input",
        required=True,
        help="Path to one SJI FITS or FITS.GZ file. Relative paths are resolved from --root.",
    )
    quicklook_parser.add_argument(
        "--roi",
        required=True,
        help="ROI bounds in x,y,width,height pixel format.",
    )
    quicklook_parser.add_argument(
        "--frame-index",
        type=int,
        default=0,
        help="Frame index to display in the quicklook plot.",
    )
    quicklook_parser.add_argument(
        "--figure-output",
        default="reports/figures/sji_quicklook.png",
        help="PNG output path for the quicklook figure.",
    )
    quicklook_parser.add_argument(
        "--series-output",
        default="data/derived/timeseries/sji_roi_timeseries.csv",
        help="CSV output path for the ROI intensity time series.",
    )
    quicklook_parser.add_argument(
        "--title",
        help="Optional custom title for the quicklook figure.",
    )

    analyze_parser = subparsers.add_parser(
        "sji-analyze",
        help="Generate target/background ROI light curves, frame statistics, and event candidates from one SJI cube.",
    )
    _add_root_argument(analyze_parser)
    analyze_parser.add_argument(
        "--input",
        required=True,
        help="Path to one SJI FITS or FITS.GZ file. Relative paths are resolved from --root.",
    )
    analyze_parser.add_argument(
        "--roi",
        help="Manual target ROI bounds in x,y,width,height pixel format. Overrides auto ROI selection.",
    )
    analyze_parser.add_argument(
        "--roi-mode",
        choices=("manual", "peak-window"),
        default="peak-window",
        help="How to resolve the target ROI when --roi is not provided.",
    )
    analyze_parser.add_argument(
        "--roi-size",
        default="40,40",
        help="ROI width,height used for auto-selected target ROI windows.",
    )
    analyze_parser.add_argument(
        "--background-roi",
        help="Manual background ROI bounds in x,y,width,height pixel format. Overrides auto background selection.",
    )
    analyze_parser.add_argument(
        "--background-mode",
        choices=("manual", "auto-dim"),
        default="auto-dim",
        help="How to resolve the background ROI when --background-roi is not provided.",
    )
    analyze_parser.add_argument(
        "--reference-frame",
        default="peak",
        help="Reference frame for plotting and auto ROI selection: first, peak, or an integer frame index.",
    )
    analyze_parser.add_argument(
        "--invalid-floor",
        type=float,
        default=-199.5,
        help="Treat values at or below this floor as invalid fill pixels.",
    )
    analyze_parser.add_argument(
        "--min-valid-fraction",
        type=float,
        default=0.8,
        help="Minimum valid-pixel fraction required for auto-selected ROI windows.",
    )
    analyze_parser.add_argument(
        "--sigma-threshold",
        type=float,
        default=3.0,
        help="Event threshold multiplier applied to the net-series MAD-based scatter.",
    )
    analyze_parser.add_argument(
        "--min-peak-delta",
        type=float,
        default=25.0,
        help="Minimum absolute rise above the baseline for event detection.",
    )
    analyze_parser.add_argument(
        "--min-duration",
        type=int,
        default=2,
        help="Minimum contiguous frames above threshold for an event candidate.",
    )
    analyze_parser.add_argument(
        "--figure-output",
        default="reports/figures/sji_analysis.png",
        help="PNG output path for the analysis figure.",
    )
    analyze_parser.add_argument(
        "--timeseries-output",
        default="data/derived/timeseries/sji_analysis_timeseries.csv",
        help="CSV output path for target/background/net ROI light curves.",
    )
    analyze_parser.add_argument(
        "--stats-output",
        default="data/derived/sji/sji_frame_statistics.csv",
        help="CSV output path for per-frame summary statistics.",
    )
    analyze_parser.add_argument(
        "--events-output",
        default="data/derived/catalogs/sji_event_candidates.csv",
        help="CSV output path for event candidates.",
    )
    analyze_parser.add_argument(
        "--summary-output",
        default="data/derived/sji/sji_analysis_summary.csv",
        help="CSV output path for the one-row analysis summary.",
    )
    analyze_parser.add_argument(
        "--title",
        help="Optional custom title for the analysis figure.",
    )

    compare_parser = subparsers.add_parser(
        "sji-compare-obs",
        help="Compare two per-OBS SJI analysis summaries side by side.",
    )
    _add_root_argument(compare_parser)
    compare_parser.add_argument(
        "--first-obs-dir",
        required=True,
        help="First observation directory, for example 20130903_062635_4000005156.",
    )
    compare_parser.add_argument(
        "--second-obs-dir",
        required=True,
        help="Second observation directory, for example 20130903_113935_4000005156.",
    )
    compare_parser.add_argument(
        "--summary-root",
        default="data/derived/sji",
        help="Directory containing per-OBS SJI analysis summary CSV files.",
    )
    compare_parser.add_argument(
        "--output",
        help=(
            "CSV output path for the pair comparison. Defaults to "
            "data/derived/sji/sji_obs_pair_comparison_<first>__<second>.csv."
        ),
    )

    audit_parser = subparsers.add_parser(
        "sji-audit-obs-pair",
        help="Re-run a duplicate-OBS pair under forced target/background ROI combinations.",
    )
    _add_root_argument(audit_parser)
    audit_parser.add_argument(
        "--first-obs-dir",
        required=True,
        help="First observation directory, for example 20130903_062635_4000005156.",
    )
    audit_parser.add_argument(
        "--second-obs-dir",
        required=True,
        help="Second observation directory, for example 20130903_113935_4000005156.",
    )
    audit_parser.add_argument(
        "--summary-root",
        default="data/derived/sji",
        help="Directory containing the baseline per-OBS SJI analysis summary CSV files.",
    )
    audit_parser.add_argument(
        "--raw-root",
        default="data/raw/iris",
        help="Directory containing raw IRIS FITS files organized by obs_dir.",
    )
    audit_parser.add_argument(
        "--audit-root",
        default="data/derived/sji/pair_audits",
        help="Directory where forced-ROI pair audit CSVs and rerun products are written.",
    )
    audit_parser.add_argument(
        "--figure-root",
        default="reports/figures/pair_audits",
        help="Directory where forced-ROI audit figures are written.",
    )
    audit_parser.add_argument(
        "--reference-frame",
        default="peak",
        help="Reference frame used when rendering audit figures: first, peak, or an integer frame index.",
    )
    audit_parser.add_argument(
        "--invalid-floor",
        type=float,
        default=-199.5,
        help="Treat values at or below this floor as invalid fill pixels.",
    )
    audit_parser.add_argument(
        "--min-valid-fraction",
        type=float,
        default=0.8,
        help="Minimum valid-pixel fraction required for the audit reruns.",
    )
    audit_parser.add_argument(
        "--sigma-threshold",
        type=float,
        default=3.0,
        help="Event threshold multiplier applied to the audit reruns.",
    )
    audit_parser.add_argument(
        "--min-peak-delta",
        type=float,
        default=25.0,
        help="Minimum absolute rise above the baseline for audit event detection.",
    )
    audit_parser.add_argument(
        "--min-duration",
        type=int,
        default=2,
        help="Minimum contiguous frames above threshold for an audit event candidate.",
    )

    return parser


def _add_root_argument(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--root", default=".", help="Project root directory.")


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
    try:
        observations = query_archive(start_day, final_day, DEFAULT_ARCHIVE_ROOTS, channel=channel)
    except RemoteArchiveError as exc:
        print(str(exc), file=sys.stderr)
        return 1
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
    try:
        target_dir, downloaded = download_observation(
            obs_dir=obs_dir,
            destination_root=destination_root,
            archive_roots=DEFAULT_ARCHIVE_ROOTS,
            sji_channels=sji_channels,
            include_raster=include_raster,
            include_sdo=include_sdo,
            overwrite=overwrite,
        )
    except RemoteArchiveError as exc:
        print(str(exc), file=sys.stderr)
        return 1
    print(f"Downloaded {len(downloaded)} file(s) to {target_dir.relative_to(root)}.")
    print(f"First file: {Path(downloaded[0]).relative_to(root)}")
    return 0


def cmd_merge_event_catalogs(root: Path, catalog_root: Path, pattern: str, output_path: Path) -> int:
    catalog_paths = sorted(catalog_root.glob(pattern))
    included_catalog_count, merged_event_count = merge_event_catalogs(catalog_paths, output_path)
    print(f"Merged {merged_event_count} event row(s) from {included_catalog_count} catalog file(s).")
    print(f"Merged catalog: {output_path.relative_to(root)}")
    return 0


def cmd_sji_quicklook(
    root: Path,
    input_path_text: str,
    roi_text: str,
    frame_index: int,
    figure_output_text: str,
    series_output_text: str,
    title: str | None,
) -> int:
    input_path = Path(input_path_text).expanduser()
    if not input_path.is_absolute():
        input_path = root / input_path
    figure_output = _resolve(str(root / figure_output_text))
    series_output = _resolve(str(root / series_output_text))

    try:
        roi = parse_roi(roi_text)
        result = generate_sji_quicklook_outputs(
            input_path=input_path.resolve(),
            roi=roi,
            frame_index=frame_index,
            figure_path=figure_output,
            series_path=series_output,
            title=title,
        )
    except (RuntimeError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print(f"Processed {result.frame_count} frame(s) with shape {result.frame_shape[1]}x{result.frame_shape[0]}.")
    print(f"Quicklook figure: {result.figure_path.relative_to(root)}")
    print(f"ROI series: {result.series_path.relative_to(root)}")
    return 0


def cmd_sji_analyze(
    root: Path,
    input_path_text: str,
    roi_text: str | None,
    roi_mode: str,
    roi_size_text: str,
    background_roi_text: str | None,
    background_mode: str,
    reference_frame: str,
    invalid_floor: float,
    min_valid_fraction: float,
    sigma_threshold: float,
    min_peak_delta: float,
    min_duration: int,
    figure_output_text: str,
    timeseries_output_text: str,
    stats_output_text: str,
    events_output_text: str,
    summary_output_text: str,
    title: str | None,
) -> int:
    input_path = Path(input_path_text).expanduser()
    if not input_path.is_absolute():
        input_path = root / input_path

    figure_output = _resolve(str(root / figure_output_text))
    timeseries_output = _resolve(str(root / timeseries_output_text))
    stats_output = _resolve(str(root / stats_output_text))
    events_output = _resolve(str(root / events_output_text))
    summary_output = _resolve(str(root / summary_output_text))

    try:
        result = generate_sji_analysis_outputs(
            input_path=input_path.resolve(),
            roi_text=roi_text,
            roi_mode=roi_mode,
            roi_size_text=roi_size_text,
            background_roi_text=background_roi_text,
            background_mode=background_mode,
            reference_frame=reference_frame,
            invalid_floor=invalid_floor,
            min_valid_fraction=min_valid_fraction,
            sigma_threshold=sigma_threshold,
            min_peak_delta=min_peak_delta,
            min_duration_frames=min_duration,
            figure_path=figure_output,
            timeseries_path=timeseries_output,
            frame_stats_path=stats_output,
            events_path=events_output,
            summary_path=summary_output,
            title=title,
        )
    except (RuntimeError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    print(f"Processed {result.frame_count} frame(s) with shape {result.frame_shape[1]}x{result.frame_shape[0]}.")
    print(f"Reference frame: {result.reference_frame_index}")
    print(f"Target ROI: {result.target_roi.as_text()}")
    print(f"Background ROI: {result.background_roi.as_text()}")
    print(
        "Event threshold: "
        f"baseline={result.baseline_intensity:.3f} sigma_mad={result.sigma_mad:.3f} "
        f"threshold={result.threshold_intensity:.3f}"
    )
    print(f"Detected {result.event_count} event candidate(s).")
    print(f"Analysis figure: {result.figure_path.relative_to(root)}")
    print(f"Analysis time series: {result.timeseries_path.relative_to(root)}")
    print(f"Frame statistics: {result.frame_stats_path.relative_to(root)}")
    print(f"Event catalog: {result.events_path.relative_to(root)}")
    print(f"Analysis summary: {result.summary_path.relative_to(root)}")
    return 0


def _default_pair_comparison_output(root: Path, summary_root: Path, first_obs_dir: str, second_obs_dir: str) -> Path:
    filename = f"sji_obs_pair_comparison_{first_obs_dir}__{second_obs_dir}.csv"
    if summary_root.is_absolute():
        return summary_root / filename
    return root / summary_root / filename


def cmd_sji_compare_obs(
    root: Path,
    first_obs_dir: str,
    second_obs_dir: str,
    summary_root_text: str,
    output_text: str | None,
) -> int:
    summary_root = Path(summary_root_text).expanduser()
    if not summary_root.is_absolute():
        summary_root = root / summary_root

    first_summary = summary_root / f"sji_analysis_summary_{first_obs_dir}.csv"
    second_summary = summary_root / f"sji_analysis_summary_{second_obs_dir}.csv"
    if not first_summary.exists():
        print(f"Missing first summary CSV: {first_summary.relative_to(root)}", file=sys.stderr)
        return 1
    if not second_summary.exists():
        print(f"Missing second summary CSV: {second_summary.relative_to(root)}", file=sys.stderr)
        return 1

    output_path = _resolve(str(root / output_text)) if output_text else _default_pair_comparison_output(
        root, summary_root, first_obs_dir, second_obs_dir
    )
    result = compare_sji_analysis_summaries(first_summary, second_summary, output_path)
    shared_obsid = result.shared_obsid or "(different obsid)"
    print(f"Compared {result.first_obs_dir} vs {result.second_obs_dir} for obsid {shared_obsid}.")
    print(f"Event counts: {result.first_event_count} vs {result.second_event_count}")
    print(f"Peak net intensity: {result.first_peak_net_intensity:.3f} vs {result.second_peak_net_intensity:.3f}")
    print(f"Threshold intensity: {result.first_threshold_intensity:.3f} vs {result.second_threshold_intensity:.3f}")
    print(f"Target ROI center shift: {result.target_roi_center_shift_pixels:.3f} px")
    print(f"Background ROI center shift: {result.background_roi_center_shift_pixels:.3f} px")
    print(f"Pair comparison: {result.output_path.relative_to(root)}")
    return 0


def cmd_sji_audit_obs_pair(
    root: Path,
    first_obs_dir: str,
    second_obs_dir: str,
    summary_root_text: str,
    raw_root_text: str,
    audit_root_text: str,
    figure_root_text: str,
    reference_frame: str,
    invalid_floor: float,
    min_valid_fraction: float,
    sigma_threshold: float,
    min_peak_delta: float,
    min_duration: int,
) -> int:
    summary_root = Path(summary_root_text).expanduser()
    if not summary_root.is_absolute():
        summary_root = root / summary_root

    raw_root = Path(raw_root_text).expanduser()
    if not raw_root.is_absolute():
        raw_root = root / raw_root

    audit_root = Path(audit_root_text).expanduser()
    if not audit_root.is_absolute():
        audit_root = root / audit_root

    figure_root = Path(figure_root_text).expanduser()
    if not figure_root.is_absolute():
        figure_root = root / figure_root

    try:
        result = run_sji_obs_pair_roi_audit(
            project_root=root,
            first_obs_dir=first_obs_dir,
            second_obs_dir=second_obs_dir,
            summary_root=summary_root,
            raw_root=raw_root,
            audit_root=audit_root,
            figure_root=figure_root,
            reference_frame=reference_frame,
            invalid_floor=invalid_floor,
            min_valid_fraction=min_valid_fraction,
            sigma_threshold=sigma_threshold,
            min_peak_delta=min_peak_delta,
            min_duration_frames=min_duration,
        )
    except (RuntimeError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 1

    shared_obsid = result.pair_id or "(different obsid)"
    print(f"Audited {first_obs_dir} vs {second_obs_dir} for obsid {shared_obsid}.")
    print(f"Forced-ROI reruns: {result.rerun_count}")
    print(f"Per-run audit table: {result.audit_output_path.relative_to(root)}")
    print(f"Pair comparison table: {result.comparison_output_path.relative_to(root)}")
    return 0


def main() -> int:
    parser = build_parser()
    args = parser.parse_args()

    root = _resolve(getattr(args, "root", "."))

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
    if args.command == "merge-event-catalogs":
        catalog_root = _resolve(str(root / args.catalog_root))
        output_path = _resolve(str(root / args.output))
        return cmd_merge_event_catalogs(root, catalog_root, args.pattern, output_path)
    if args.command == "sji-quicklook":
        return cmd_sji_quicklook(
            root,
            args.input,
            args.roi,
            args.frame_index,
            args.figure_output,
            args.series_output,
            args.title,
        )
    if args.command == "sji-analyze":
        return cmd_sji_analyze(
            root,
            args.input,
            args.roi,
            args.roi_mode,
            args.roi_size,
            args.background_roi,
            args.background_mode,
            args.reference_frame,
            args.invalid_floor,
            args.min_valid_fraction,
            args.sigma_threshold,
            args.min_peak_delta,
            args.min_duration,
            args.figure_output,
            args.timeseries_output,
            args.stats_output,
            args.events_output,
            args.summary_output,
            args.title,
        )
    if args.command == "sji-compare-obs":
        return cmd_sji_compare_obs(
            root,
            args.first_obs_dir,
            args.second_obs_dir,
            args.summary_root,
            args.output,
        )
    if args.command == "sji-audit-obs-pair":
        return cmd_sji_audit_obs_pair(
            root,
            args.first_obs_dir,
            args.second_obs_dir,
            args.summary_root,
            args.raw_root,
            args.audit_root,
            args.figure_root,
            args.reference_frame,
            args.invalid_floor,
            args.min_valid_fraction,
            args.sigma_threshold,
            args.min_peak_delta,
            args.min_duration,
        )

    parser.error("Unknown command.")
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
