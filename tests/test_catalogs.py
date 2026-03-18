from __future__ import annotations

import csv
from pathlib import Path
import tempfile
import unittest

from iris_solar_uv_data.catalogs import merge_event_catalogs


class MergeEventCatalogsTests(unittest.TestCase):
    def test_merge_preserves_obs_dir_and_assigns_global_ids(self) -> None:
        with tempfile.TemporaryDirectory() as tmp_dir:
            root = Path(tmp_dir)
            first = root / "sji_event_candidates_20130903_041222_4182010156.csv"
            second = root / "sji_event_candidates_20130903_080941_4000257165.csv"
            output = root / "sji_event_candidates_merged_v0.csv"

            first.write_text(
                "\n".join(
                    [
                        "event_id,obsid,obs_dir,channel,start_frame,end_frame,peak_frame,duration_frames,start_timestamp_utc,end_timestamp_utc,peak_timestamp_utc,peak_intensity,target_peak_intensity,background_level,background_at_peak,baseline_intensity,sigma_mad,threshold_intensity,roi_x,roi_y,roi_width,roi_height",
                        "1,4182010156,20130903_041222_4182010156,1400,1,2,2,2,2013-09-03T04:12:22,2013-09-03T04:13:26,2013-09-03T04:13:26,100,110,10,11,20,3,29,1,2,40,40",
                    ]
                ),
                encoding="utf-8",
            )
            second.write_text(
                "\n".join(
                    [
                        "event_id,obsid,channel,start_frame,end_frame,peak_frame,duration_frames,start_timestamp_utc,end_timestamp_utc,peak_timestamp_utc,peak_intensity,target_peak_intensity,background_level,background_at_peak,baseline_intensity,sigma_mad,threshold_intensity,roi_x,roi_y,roi_width,roi_height",
                        "1,4000257165,1400,5,8,6,4,2013-09-03T08:10:00,2013-09-03T08:11:00,2013-09-03T08:10:20,200,220,20,22,30,4,42,3,4,40,40",
                    ]
                ),
                encoding="utf-8",
            )

            included_catalog_count, merged_event_count = merge_event_catalogs([first, second], output)

            self.assertEqual(included_catalog_count, 2)
            self.assertEqual(merged_event_count, 2)

            with output.open(newline="", encoding="utf-8") as handle:
                rows = list(csv.DictReader(handle))

        self.assertEqual([row["merged_event_id"] for row in rows], ["1", "2"])
        self.assertEqual(rows[0]["obs_dir"], "20130903_041222_4182010156")
        self.assertEqual(rows[1]["obs_dir"], "20130903_080941_4000257165")
        self.assertEqual(rows[1]["source_catalog"], second.name)
