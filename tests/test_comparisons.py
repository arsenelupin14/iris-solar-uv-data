from __future__ import annotations

import csv
from pathlib import Path
import tempfile
import unittest

from iris_solar_uv_data.comparisons import compare_sji_analysis_summaries


class CompareSjiAnalysisSummariesTests(unittest.TestCase):
    def test_compare_outputs_pair_level_deltas(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            first = root / "sji_analysis_summary_20130903_062635_4000005156.csv"
            second = root / "sji_analysis_summary_20130903_113935_4000005156.csv"
            output = root / "pair.csv"

            header = (
                "obsid,obs_dir,channel,frame_count,frame_height,frame_width,start_timestamp_utc,end_timestamp_utc,"
                "reference_frame_index,target_roi_x,target_roi_y,target_roi_width,target_roi_height,"
                "background_roi_x,background_roi_y,background_roi_width,background_roi_height,"
                "baseline_intensity,sigma_mad,threshold_intensity,event_count,valid_frame_count,missing_frame_count,"
                "min_valid_fraction,median_valid_fraction,max_frame_p99_intensity,peak_net_frame,peak_timestamp_utc,"
                "peak_net_intensity,target_peak_intensity,background_at_peak,median_target_intensity,"
                "median_background_intensity"
            )
            first.write_text(
                "\n".join(
                    [
                        header,
                        (
                            "4000005156,20130903_062635_4000005156,1400,80,772,1508,2013-09-03T06:26:35,"
                            "2013-09-03T06:42:13,6,759,72,40,40,548,663,40,40,176.413750,21.730380,241.604891,"
                            "1,79,1,0.000000,0.436390,250.000000,1,2013-09-03T06:26:47,368.490728,377.226040,"
                            "8.735312,182.000000,8.500000"
                        ),
                    ]
                ),
                encoding="utf-8",
            )
            second.write_text(
                "\n".join(
                    [
                        header,
                        (
                            "4000005156,20130903_113935_4000005156,1400,32,771,1507,2013-09-03T11:39:35,"
                            "2013-09-03T11:45:50,6,722,181,40,40,541,251,40,40,170.791000,42.280333,297.632000,"
                            "0,32,0,0.437224,0.437233,209.250000,22,2013-09-03T11:43:53,240.697969,249.753594,"
                            "9.055625,171.800000,8.000000"
                        ),
                    ]
                ),
                encoding="utf-8",
            )

            result = compare_sji_analysis_summaries(first, second, output)

            with output.open(newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))

        self.assertEqual(result.shared_obsid, "4000005156")
        self.assertEqual(result.first_event_count, 1)
        self.assertEqual(result.second_event_count, 0)
        self.assertAlmostEqual(result.first_peak_net_intensity, 368.490728)
        self.assertAlmostEqual(result.second_threshold_intensity, 297.632)
        self.assertEqual(len(rows), 1)
        self.assertEqual(rows[0]["event_count_delta_second_minus_first"], "-1")
        self.assertEqual(rows[0]["stronger_peak_obs_dir"], "20130903_062635_4000005156")
        self.assertEqual(rows[0]["more_events_obs_dir"], "20130903_062635_4000005156")


if __name__ == "__main__":
    unittest.main()
