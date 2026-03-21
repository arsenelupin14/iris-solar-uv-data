from __future__ import annotations

import unittest

from iris_solar_uv_data.cli import build_parser


class CliParserTests(unittest.TestCase):
    def setUp(self) -> None:
        self.parser = build_parser()

    def test_query_archive_includes_root_argument(self) -> None:
        args = self.parser.parse_args(["query-archive", "--start-date", "2022-04-02"])
        self.assertEqual(args.root, ".")

    def test_download_obs_includes_root_argument(self) -> None:
        args = self.parser.parse_args(["download-obs", "--obs-dir", "20220402_041952_3600260076"])
        self.assertEqual(args.root, ".")

    def test_merge_event_catalogs_includes_root_argument(self) -> None:
        args = self.parser.parse_args(["merge-event-catalogs"])
        self.assertEqual(args.root, ".")

    def test_sji_analyze_includes_root_argument(self) -> None:
        args = self.parser.parse_args(["sji-analyze", "--input", "data/raw/iris/example.fits.gz"])
        self.assertEqual(args.root, ".")

    def test_sji_compare_obs_includes_root_argument(self) -> None:
        args = self.parser.parse_args(
            [
                "sji-compare-obs",
                "--first-obs-dir",
                "20130903_062635_4000005156",
                "--second-obs-dir",
                "20130903_113935_4000005156",
            ]
        )
        self.assertEqual(args.root, ".")

    def test_sji_audit_obs_pair_includes_root_argument(self) -> None:
        args = self.parser.parse_args(
            [
                "sji-audit-obs-pair",
                "--first-obs-dir",
                "20130903_062635_4000005156",
                "--second-obs-dir",
                "20130903_113935_4000005156",
            ]
        )
        self.assertEqual(args.root, ".")


if __name__ == "__main__":
    unittest.main()
