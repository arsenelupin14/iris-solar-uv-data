from __future__ import annotations

from pathlib import Path
import unittest

from iris_solar_uv_data.metadata import infer_obs_dir_from_name, infer_obsid_from_name


class MetadataInferenceTests(unittest.TestCase):
    def test_infers_obs_dir_from_iris_filename(self) -> None:
        path = Path("data/raw/iris/4000257165/iris_l2_20130903_080941_4000257165_SJI_1400_t000.fits.gz")
        self.assertEqual(infer_obs_dir_from_name(path), "20130903_080941_4000257165")
        self.assertEqual(infer_obsid_from_name(path), "4000257165")

    def test_falls_back_to_obs_dir_parent_name(self) -> None:
        path = Path("data/raw/iris/20130903_062635_4000005156/custom_name.fits.gz")
        self.assertEqual(infer_obs_dir_from_name(path), "20130903_062635_4000005156")
