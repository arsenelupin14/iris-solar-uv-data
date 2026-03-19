from __future__ import annotations

import importlib.util
import math
import unittest

from iris_solar_uv_data.sji import (
    RoiBounds,
    build_analysis_summary,
    compute_frame_statistics,
    detect_events,
    extract_roi_mean_series,
    parse_roi_size,
    resolve_reference_frame_index,
    select_background_roi,
    select_peak_roi,
)


NUMPY_AVAILABLE = importlib.util.find_spec("numpy") is not None


@unittest.skipUnless(NUMPY_AVAILABLE, "numpy is required for SJI analysis tests")
class SjiAnalysisTests(unittest.TestCase):
    def setUp(self) -> None:
        import numpy as np

        self.np = np
        self.cube = np.full((8, 6, 6), -200.0, dtype=float)
        target_values = [5.0, 6.0, 7.0, 5.0, 50.0, 60.0, 6.0, -200.0]
        for frame_index, target_value in enumerate(target_values):
            if frame_index == 7:
                continue
            self.cube[frame_index, 1:5, 0:6] = 10.0
            self.cube[frame_index, 1:3, 4:6] = 2.0
            self.cube[frame_index, 2:4, 1:3] = target_value

        self.frame_times = [f"t{frame_index}" for frame_index in range(self.cube.shape[0])]
        self.target_roi = RoiBounds(x=1, y=2, width=2, height=2)
        self.background_roi = RoiBounds(x=4, y=1, width=2, height=2)

    def test_parse_roi_size(self) -> None:
        self.assertEqual(parse_roi_size("40,20"), (40, 20))
        with self.assertRaises(ValueError):
            parse_roi_size("40")

    def test_extract_roi_series_ignores_invalid_fill(self) -> None:
        series = extract_roi_mean_series(self.cube, self.target_roi, invalid_floor=-199.5)
        self.assertEqual(series.shape[0], 8)
        self.assertAlmostEqual(float(series[0]), 5.0)
        self.assertAlmostEqual(float(series[5]), 60.0)
        self.assertTrue(math.isnan(float(series[7])))

    def test_auto_target_and_background_roi_selection(self) -> None:
        peak_roi = select_peak_roi(self.cube[5], 2, 2, invalid_floor=-199.5, min_valid_fraction=1.0)
        background_roi = select_background_roi(
            self.cube[5],
            peak_roi,
            2,
            2,
            invalid_floor=-199.5,
            min_valid_fraction=1.0,
        )

        self.assertEqual(peak_roi, self.target_roi)
        self.assertEqual(background_roi, self.background_roi)

    def test_reference_frame_and_event_detection(self) -> None:
        target_series = extract_roi_mean_series(self.cube, self.target_roi, invalid_floor=-199.5)
        background_series = extract_roi_mean_series(self.cube, self.background_roi, invalid_floor=-199.5)
        net_series = target_series - background_series
        frame_stats = compute_frame_statistics(self.cube, self.frame_times, invalid_floor=-199.5)

        self.assertEqual(resolve_reference_frame_index("peak", frame_stats), 5)
        self.assertEqual(frame_stats[7].valid_fraction, 0.0)

        events, baseline, sigma_mad, threshold = detect_events(
            target_series=target_series,
            background_series=background_series,
            net_series=net_series,
            frame_times=self.frame_times,
            obsid="4182010156",
            obs_dir="20130903_041222_4182010156",
            channel="1400",
            roi=self.target_roi,
            sigma_threshold=3.0,
            min_peak_delta=10.0,
            min_duration_frames=2,
        )

        self.assertEqual(len(events), 1)
        self.assertAlmostEqual(baseline, 4.0)
        self.assertAlmostEqual(round(sigma_mad, 4), 1.4826)
        self.assertAlmostEqual(threshold, 14.0)
        self.assertEqual(events[0].start_frame, 4)
        self.assertEqual(events[0].end_frame, 5)
        self.assertEqual(events[0].peak_frame, 5)
        self.assertAlmostEqual(events[0].peak_intensity, 58.0)

    def test_build_analysis_summary_keeps_zero_event_context(self) -> None:
        target_series = extract_roi_mean_series(self.cube, self.target_roi, invalid_floor=-199.5)
        background_series = extract_roi_mean_series(self.cube, self.background_roi, invalid_floor=-199.5)
        net_series = target_series - background_series
        frame_stats = compute_frame_statistics(self.cube, self.frame_times, invalid_floor=-199.5)

        summary = build_analysis_summary(
            obsid="4182010156",
            obs_dir="20130903_041222_4182010156",
            channel="1400",
            frame_shape=(6, 6),
            frame_times=self.frame_times,
            frame_stats=frame_stats,
            reference_frame_index=5,
            target_roi=self.target_roi,
            background_roi=self.background_roi,
            target_series=target_series,
            background_series=background_series,
            net_series=net_series,
            baseline=4.0,
            sigma_mad=1.4826,
            threshold=14.0,
            event_count=0,
        )

        self.assertEqual(summary.event_count, 0)
        self.assertEqual(summary.reference_frame_index, 5)
        self.assertEqual(summary.target_roi_x, 1)
        self.assertEqual(summary.background_roi_x, 4)
        self.assertEqual(summary.peak_net_frame, 5)
        self.assertAlmostEqual(summary.peak_net_intensity, 58.0)
        self.assertEqual(summary.missing_frame_count, 1)


if __name__ == "__main__":
    unittest.main()
