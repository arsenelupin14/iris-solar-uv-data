from __future__ import annotations

import csv
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from iris_solar_uv_data.pair_audits import build_pair_roi_audit_scenarios, run_sji_obs_pair_roi_audit


SUMMARY_HEADER = (
    "obsid,obs_dir,channel,frame_count,frame_height,frame_width,start_timestamp_utc,end_timestamp_utc,"
    "reference_frame_index,target_roi_x,target_roi_y,target_roi_width,target_roi_height,"
    "background_roi_x,background_roi_y,background_roi_width,background_roi_height,"
    "baseline_intensity,sigma_mad,threshold_intensity,event_count,valid_frame_count,missing_frame_count,"
    "min_valid_fraction,median_valid_fraction,max_frame_p99_intensity,peak_net_frame,peak_timestamp_utc,"
    "peak_net_intensity,target_peak_intensity,background_at_peak,median_target_intensity,"
    "median_background_intensity"
)


def _write_summary(path: Path, row: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text("\n".join([SUMMARY_HEADER, row]), encoding="utf-8")


class PairAuditTests(unittest.TestCase):
    def test_build_pair_roi_audit_scenarios_returns_four_combinations(self) -> None:
        scenarios = build_pair_roi_audit_scenarios(
            "20130903_062635_4000005156",
            "20130903_113935_4000005156",
        )

        self.assertEqual(len(scenarios), 4)
        self.assertEqual(scenarios[0].scenario_id, "target-first__background-first")
        self.assertEqual(scenarios[-1].scenario_id, "target-second__background-second")

    def test_run_pair_roi_audit_writes_matrix_outputs(self) -> None:
        first_obs_dir = "20130903_062635_4000005156"
        second_obs_dir = "20130903_113935_4000005156"
        first_row = (
            "4000005156,20130903_062635_4000005156,1400,80,772,1508,2013-09-03T06:26:35.600000,"
            "2013-09-03T06:42:02.096200,6,759,72,40,40,548,663,40,40,176.413750,21.730380,241.604891,"
            "1,79,1,0.000000,0.436391,251.250000,1,2013-09-03T06:26:47.327800,368.490728,377.226040,"
            "8.735312,179.763984,8.904609"
        )
        second_row = (
            "4000005156,20130903_113935_4000005156,1400,32,771,1507,2013-09-03T11:39:35.600000,"
            "2013-09-03T11:45:38.802200,6,722,181,40,40,541,251,40,40,170.790781,42.280277,297.631613,"
            "0,32,0,0.437224,0.437232,209.250000,22,2013-09-03T11:43:53.356400,240.697969,249.753594,"
            "9.055625,167.601094,8.128594"
        )
        rerun_rows = {
            (first_obs_dir, "759,72,40,40", "541,251,40,40"): (
                "4000005156,20130903_062635_4000005156,1400,80,772,1508,2013-09-03T06:26:35.600000,"
                "2013-09-03T06:42:02.096200,6,759,72,40,40,541,251,40,40,157.598789,24.903336,232.308798,"
                "1,79,1,0.000000,0.436391,251.250000,1,2013-09-03T06:26:47.327800,350.194322,377.226040,"
                "27.031719,179.763984,29.311953"
            ),
            (first_obs_dir, "722,181,40,40", "548,663,40,40"): (
                "4000005156,20130903_062635_4000005156,1400,80,772,1508,2013-09-03T06:26:35.600000,"
                "2013-09-03T06:42:02.096200,6,722,181,40,40,548,663,40,40,25.145156,2.635901,50.145156,"
                "0,79,1,0.000000,0.436391,251.250000,22,2013-09-03T06:30:53.611600,51.145000,59.959531,"
                "8.814531,34.424844,8.904609"
            ),
            (first_obs_dir, "722,181,40,40", "541,251,40,40"): (
                "4000005156,20130903_062635_4000005156,1400,80,772,1508,2013-09-03T06:26:35.600000,"
                "2013-09-03T06:42:02.096200,6,722,181,40,40,541,251,40,40,5.119863,4.567972,30.119863,"
                "0,79,1,0.000000,0.436391,251.250000,70,2013-09-03T06:40:16.546000,30.211875,60.848906,"
                "30.637031,34.424844,29.311953"
            ),
            (second_obs_dir, "759,72,40,40", "548,663,40,40"): (
                "4000005156,20130903_113935_4000005156,1400,32,771,1507,2013-09-03T11:39:35.600000,"
                "2013-09-03T11:45:38.802200,6,759,72,40,40,548,663,40,40,33.299531,15.619770,80.158842,"
                "0,32,0,0.437224,0.437232,209.250000,5,2013-09-03T11:40:34.181000,52.539062,125.709844,"
                "73.170781,100.510859,70.905313"
            ),
            (second_obs_dir, "759,72,40,40", "541,251,40,40"): (
                "4000005156,20130903_113935_4000005156,1400,32,771,1507,2013-09-03T11:39:35.600000,"
                "2013-09-03T11:45:38.802200,6,759,72,40,40,541,251,40,40,90.685781,17.089166,141.953278,"
                "0,32,0,0.437224,0.437232,209.250000,5,2013-09-03T11:40:34.181000,117.636562,125.709844,"
                "8.073281,100.510859,8.128594"
            ),
            (second_obs_dir, "722,181,40,40", "548,663,40,40"): (
                "4000005156,20130903_113935_4000005156,1400,32,771,1507,2013-09-03T11:39:35.600000,"
                "2013-09-03T11:45:38.802200,6,722,181,40,40,548,663,40,40,107.438026,42.713706,235.579144,"
                "0,32,0,0.437224,0.437232,209.250000,22,2013-09-03T11:43:53.356400,180.562344,249.753594,"
                "69.191250,167.601094,70.905313"
            ),
        }

        def fake_generate(**kwargs):
            key = (
                Path(kwargs["input_path"]).parent.name,
                kwargs["roi_text"],
                kwargs["background_roi_text"],
            )
            row = rerun_rows[key]
            _write_summary(kwargs["summary_path"], row)
            kwargs["events_path"].parent.mkdir(parents=True, exist_ok=True)
            kwargs["events_path"].write_text("event_id\n", encoding="utf-8")
            kwargs["timeseries_path"].parent.mkdir(parents=True, exist_ok=True)
            kwargs["timeseries_path"].write_text("frame_index\n", encoding="utf-8")
            kwargs["frame_stats_path"].parent.mkdir(parents=True, exist_ok=True)
            kwargs["frame_stats_path"].write_text("frame_index\n", encoding="utf-8")
            kwargs["figure_path"].parent.mkdir(parents=True, exist_ok=True)
            kwargs["figure_path"].write_text("png", encoding="utf-8")
            return object()

        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            summary_root = root / "data/derived/sji"
            raw_root = root / "data/raw/iris"
            audit_root = root / "data/derived/sji/pair_audits"
            figure_root = root / "reports/figures/pair_audits"

            _write_summary(summary_root / f"sji_analysis_summary_{first_obs_dir}.csv", first_row)
            _write_summary(summary_root / f"sji_analysis_summary_{second_obs_dir}.csv", second_row)
            for obs_dir in (first_obs_dir, second_obs_dir):
                obs_root = raw_root / obs_dir
                obs_root.mkdir(parents=True, exist_ok=True)
                (obs_root / f"iris_l2_{obs_dir}_SJI_1400_t000.fits.gz").write_text("fits", encoding="utf-8")

            with patch("iris_solar_uv_data.pair_audits.generate_sji_analysis_outputs", side_effect=fake_generate):
                result = run_sji_obs_pair_roi_audit(
                    project_root=root,
                    first_obs_dir=first_obs_dir,
                    second_obs_dir=second_obs_dir,
                    summary_root=summary_root,
                    raw_root=raw_root,
                    audit_root=audit_root,
                    figure_root=figure_root,
                    reference_frame="peak",
                    invalid_floor=-199.5,
                    min_valid_fraction=0.8,
                    sigma_threshold=3.0,
                    min_peak_delta=25.0,
                    min_duration_frames=2,
                )

            with result.audit_output_path.open(newline="", encoding="utf-8") as handle:
                audit_rows = list(csv.DictReader(handle))
            with result.comparison_output_path.open(newline="", encoding="utf-8") as handle:
                comparison_rows = list(csv.DictReader(handle))

        self.assertEqual(result.pair_id, "4000005156")
        self.assertEqual(result.rerun_count, 6)
        self.assertEqual(len(audit_rows), 8)
        self.assertEqual(len(comparison_rows), 4)
        self.assertEqual(audit_rows[0]["analysis_source"], "summary-root")
        self.assertEqual(audit_rows[-1]["analysis_source"], "summary-root")

        first_first = next(row for row in comparison_rows if row["scenario_id"] == "target-first__background-first")
        first_second = next(row for row in comparison_rows if row["scenario_id"] == "target-first__background-second")
        self.assertEqual(first_first["first_event_count"], "1")
        self.assertEqual(first_first["second_event_count"], "0")
        self.assertEqual(first_first["more_events_obs_dir"], first_obs_dir)
        self.assertEqual(first_second["event_count_delta_second_minus_first"], "-1")


if __name__ == "__main__":
    unittest.main()
