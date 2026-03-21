from __future__ import annotations

import csv
import math
from dataclasses import dataclass
from pathlib import Path

from iris_solar_uv_data.comparisons import (
    PAIR_COMPARISON_COLUMNS,
    SUMMARY_COLUMNS,
    build_sji_analysis_pair_comparison_row,
    load_sji_analysis_summary,
)
from iris_solar_uv_data.sji import RoiBounds, generate_sji_analysis_outputs


PAIR_ROI_AUDIT_COLUMNS = (
    "scenario_id",
    "target_roi_source_obs_dir",
    "background_roi_source_obs_dir",
    "analysis_source",
    "input_path",
    *SUMMARY_COLUMNS,
    "peak_minus_threshold",
    "summary_path",
    "events_path",
    "timeseries_path",
    "frame_stats_path",
    "figure_path",
)

PAIR_ROI_AUDIT_COMPARISON_COLUMNS = (
    "scenario_id",
    "target_roi_source_obs_dir",
    "background_roi_source_obs_dir",
    *PAIR_COMPARISON_COLUMNS,
)


@dataclass(slots=True, frozen=True)
class RoiAuditScenario:
    scenario_id: str
    target_source_obs_dir: str
    background_source_obs_dir: str


@dataclass(slots=True)
class SjiObsPairRoiAuditResult:
    pair_id: str
    pair_label: str
    audit_output_path: Path
    comparison_output_path: Path
    rerun_count: int


def build_pair_roi_audit_scenarios(first_obs_dir: str, second_obs_dir: str) -> tuple[RoiAuditScenario, ...]:
    labels = (("first", first_obs_dir), ("second", second_obs_dir))
    return tuple(
        RoiAuditScenario(
            scenario_id=f"target-{target_label}__background-{background_label}",
            target_source_obs_dir=target_obs_dir,
            background_source_obs_dir=background_obs_dir,
        )
        for target_label, target_obs_dir in labels
        for background_label, background_obs_dir in labels
    )


def _as_float(row: dict[str, str], key: str) -> float:
    value = (row.get(key) or "").strip()
    if not value:
        return float("nan")
    return float(value)


def _format_float(value: float) -> str:
    if not math.isfinite(value):
        return ""
    return f"{value:.6f}"


def _maybe_relative(path: Path | None, project_root: Path) -> str:
    if path is None:
        return ""
    try:
        return str(path.relative_to(project_root))
    except ValueError:
        return str(path)


def _roi_from_summary_row(row: dict[str, str], prefix: str) -> RoiBounds:
    return RoiBounds(
        x=int(row[f"{prefix}_x"]),
        y=int(row[f"{prefix}_y"]),
        width=int(row[f"{prefix}_width"]),
        height=int(row[f"{prefix}_height"]),
    )


def _find_sji_input_file(raw_root: Path, obs_dir: str, channel: str) -> Path:
    obs_root = raw_root / obs_dir
    if not obs_root.exists():
        raise RuntimeError(f"Missing raw observation directory: {obs_root}")

    patterns = [f"*SJI_{channel}*.fits", f"*SJI_{channel}*.fits.gz"] if channel else ["*SJI_*.fits", "*SJI_*.fits.gz"]
    candidates: list[Path] = []
    for pattern in patterns:
        candidates.extend(sorted(obs_root.glob(pattern)))
    if not candidates:
        channel_hint = f" channel {channel}" if channel else ""
        raise RuntimeError(f"No SJI FITS files were found for {obs_dir}{channel_hint} under {obs_root}.")
    return candidates[0]


def _build_run_paths(
    audit_root: Path,
    figure_root: Path,
    pair_label: str,
    scenario_id: str,
    obs_dir: str,
) -> dict[str, Path]:
    run_root = audit_root / pair_label / scenario_id / obs_dir
    return {
        "summary": run_root / f"sji_analysis_summary_{obs_dir}.csv",
        "events": run_root / f"sji_event_candidates_{obs_dir}.csv",
        "timeseries": run_root / f"sji_analysis_timeseries_{obs_dir}.csv",
        "frame_stats": run_root / f"sji_frame_statistics_{obs_dir}.csv",
        "figure": figure_root / pair_label / f"{scenario_id}__{obs_dir}.png",
    }


def _needs_rerun(analyzed_obs_dir: str, scenario: RoiAuditScenario, first_obs_dir: str, second_obs_dir: str) -> bool:
    if analyzed_obs_dir == first_obs_dir:
        return not (
            scenario.target_source_obs_dir == first_obs_dir and scenario.background_source_obs_dir == first_obs_dir
        )
    if analyzed_obs_dir == second_obs_dir:
        return not (
            scenario.target_source_obs_dir == second_obs_dir and scenario.background_source_obs_dir == second_obs_dir
        )
    return True


def _build_audit_row(
    *,
    project_root: Path,
    scenario: RoiAuditScenario,
    analysis_source: str,
    input_path: Path,
    summary_row: dict[str, str],
    summary_path: Path,
    events_path: Path | None = None,
    timeseries_path: Path | None = None,
    frame_stats_path: Path | None = None,
    figure_path: Path | None = None,
) -> dict[str, str]:
    peak_minus_threshold = _as_float(summary_row, "peak_net_intensity") - _as_float(summary_row, "threshold_intensity")
    row = {
        "scenario_id": scenario.scenario_id,
        "target_roi_source_obs_dir": scenario.target_source_obs_dir,
        "background_roi_source_obs_dir": scenario.background_source_obs_dir,
        "analysis_source": analysis_source,
        "input_path": _maybe_relative(input_path, project_root),
        "peak_minus_threshold": _format_float(peak_minus_threshold),
        "summary_path": _maybe_relative(summary_path, project_root),
        "events_path": _maybe_relative(events_path, project_root),
        "timeseries_path": _maybe_relative(timeseries_path, project_root),
        "frame_stats_path": _maybe_relative(frame_stats_path, project_root),
        "figure_path": _maybe_relative(figure_path, project_root),
    }
    row.update({column: summary_row.get(column, "") for column in SUMMARY_COLUMNS})
    return row


def _write_rows_csv(output_path: Path, fieldnames: tuple[str, ...], rows: list[dict[str, str]]) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    with output_path.open("w", newline="", encoding="utf-8") as handle:
        writer = csv.DictWriter(handle, fieldnames=fieldnames)
        writer.writeheader()
        for row in rows:
            writer.writerow(row)


def run_sji_obs_pair_roi_audit(
    *,
    project_root: Path,
    first_obs_dir: str,
    second_obs_dir: str,
    summary_root: Path,
    raw_root: Path,
    audit_root: Path,
    figure_root: Path,
    reference_frame: str,
    invalid_floor: float,
    min_valid_fraction: float,
    sigma_threshold: float,
    min_peak_delta: float,
    min_duration_frames: int,
) -> SjiObsPairRoiAuditResult:
    pair_label = f"{first_obs_dir}__{second_obs_dir}"
    source_summary_paths = {
        first_obs_dir: summary_root / f"sji_analysis_summary_{first_obs_dir}.csv",
        second_obs_dir: summary_root / f"sji_analysis_summary_{second_obs_dir}.csv",
    }
    for summary_path in source_summary_paths.values():
        if not summary_path.exists():
            raise RuntimeError(f"Missing source summary CSV: {summary_path}")

    source_rows = {obs_dir: load_sji_analysis_summary(path) for obs_dir, path in source_summary_paths.items()}
    input_paths = {
        obs_dir: _find_sji_input_file(raw_root, obs_dir, source_rows[obs_dir].get("channel", ""))
        for obs_dir in (first_obs_dir, second_obs_dir)
    }
    scenarios = build_pair_roi_audit_scenarios(first_obs_dir, second_obs_dir)

    audit_rows: list[dict[str, str]] = []
    comparison_rows: list[dict[str, str]] = []
    rerun_count = 0

    for scenario in scenarios:
        target_roi = _roi_from_summary_row(source_rows[scenario.target_source_obs_dir], "target_roi")
        background_roi = _roi_from_summary_row(source_rows[scenario.background_source_obs_dir], "background_roi")
        scenario_rows: dict[str, dict[str, str]] = {}

        for analyzed_obs_dir in (first_obs_dir, second_obs_dir):
            input_path = input_paths[analyzed_obs_dir]
            if not _needs_rerun(analyzed_obs_dir, scenario, first_obs_dir, second_obs_dir):
                summary_path = source_summary_paths[analyzed_obs_dir]
                summary_row = source_rows[analyzed_obs_dir]
                audit_rows.append(
                    _build_audit_row(
                        project_root=project_root,
                        scenario=scenario,
                        analysis_source="summary-root",
                        input_path=input_path,
                        summary_row=summary_row,
                        summary_path=summary_path,
                    )
                )
                scenario_rows[analyzed_obs_dir] = summary_row
                continue

            run_paths = _build_run_paths(audit_root, figure_root, pair_label, scenario.scenario_id, analyzed_obs_dir)
            generate_sji_analysis_outputs(
                input_path=input_path,
                roi_text=target_roi.as_text(),
                roi_mode="manual",
                roi_size_text=f"{target_roi.width},{target_roi.height}",
                background_roi_text=background_roi.as_text(),
                background_mode="manual",
                reference_frame=reference_frame,
                invalid_floor=invalid_floor,
                min_valid_fraction=min_valid_fraction,
                sigma_threshold=sigma_threshold,
                min_peak_delta=min_peak_delta,
                min_duration_frames=min_duration_frames,
                figure_path=run_paths["figure"],
                timeseries_path=run_paths["timeseries"],
                frame_stats_path=run_paths["frame_stats"],
                events_path=run_paths["events"],
                summary_path=run_paths["summary"],
                title=f"{analyzed_obs_dir} {scenario.scenario_id}",
            )
            rerun_count += 1
            summary_row = load_sji_analysis_summary(run_paths["summary"])
            audit_rows.append(
                _build_audit_row(
                    project_root=project_root,
                    scenario=scenario,
                    analysis_source="rerun",
                    input_path=input_path,
                    summary_row=summary_row,
                    summary_path=run_paths["summary"],
                    events_path=run_paths["events"],
                    timeseries_path=run_paths["timeseries"],
                    frame_stats_path=run_paths["frame_stats"],
                    figure_path=run_paths["figure"],
                )
            )
            scenario_rows[analyzed_obs_dir] = summary_row

        comparison_row = {
            "scenario_id": scenario.scenario_id,
            "target_roi_source_obs_dir": scenario.target_source_obs_dir,
            "background_roi_source_obs_dir": scenario.background_source_obs_dir,
        }
        comparison_row.update(
            build_sji_analysis_pair_comparison_row(
                scenario_rows[first_obs_dir],
                scenario_rows[second_obs_dir],
            )
        )
        comparison_rows.append(comparison_row)

    audit_output_path = audit_root / f"sji_obs_pair_roi_audit_{pair_label}.csv"
    comparison_output_path = audit_root / f"sji_obs_pair_roi_comparisons_{pair_label}.csv"
    _write_rows_csv(audit_output_path, PAIR_ROI_AUDIT_COLUMNS, audit_rows)
    _write_rows_csv(comparison_output_path, PAIR_ROI_AUDIT_COMPARISON_COLUMNS, comparison_rows)

    return SjiObsPairRoiAuditResult(
        pair_id=comparison_rows[0].get("shared_obsid", "") if comparison_rows else "",
        pair_label=pair_label,
        audit_output_path=audit_output_path,
        comparison_output_path=comparison_output_path,
        rerun_count=rerun_count,
    )
