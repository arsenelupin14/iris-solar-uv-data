from __future__ import annotations

from datetime import date
from pathlib import Path
import tempfile
from urllib.error import HTTPError, URLError
import unittest
from unittest.mock import patch

from iris_solar_uv_data.remote_archive import (
    RemoteArchiveNotFoundError,
    RemoteArchiveUnavailableError,
    _download_file,
    download_observation,
    fetch_text_with_fallback,
    query_archive,
)


class FetchTextWithFallbackTests(unittest.TestCase):
    def test_raises_not_found_when_all_roots_return_404(self) -> None:
        not_found = HTTPError("https://example.com/archive", 404, "Not Found", hdrs=None, fp=None)
        with patch("iris_solar_uv_data.remote_archive._fetch_text", side_effect=[not_found, not_found]):
            with self.assertRaises(RemoteArchiveNotFoundError):
                fetch_text_with_fallback(["https://example.com/a", "https://example.com/b"])

    def test_raises_unavailable_when_all_roots_fail_connectivity(self) -> None:
        unavailable = URLError("temporary failure in name resolution")
        with patch("iris_solar_uv_data.remote_archive._fetch_text", side_effect=[unavailable, unavailable]):
            with self.assertRaises(RemoteArchiveUnavailableError):
                fetch_text_with_fallback(["https://example.com/a", "https://example.com/b"])


class QueryArchiveTests(unittest.TestCase):
    def test_returns_empty_when_requested_day_is_missing(self) -> None:
        with patch(
            "iris_solar_uv_data.remote_archive.list_day_observation_dirs",
            side_effect=RemoteArchiveNotFoundError("missing day"),
        ):
            observations = query_archive(date(2022, 4, 2), date(2022, 4, 2), ["https://example.com/"])
        self.assertEqual(observations, [])

    def test_raises_when_archive_is_unavailable_for_all_days(self) -> None:
        with patch(
            "iris_solar_uv_data.remote_archive.list_day_observation_dirs",
            side_effect=RemoteArchiveUnavailableError("dns failure"),
        ):
            with self.assertRaises(RemoteArchiveUnavailableError):
                query_archive(date(2022, 4, 2), date(2022, 4, 2), ["https://example.com/"])


class DownloadFileTests(unittest.TestCase):
    def test_rejects_incomplete_downloads(self) -> None:
        class FakeResponse:
            headers = {"Content-Length": "10"}

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def read(self, _size: int) -> bytes:
                if getattr(self, "_consumed", False):
                    return b""
                self._consumed = True
                return b"12345"

        with tempfile.TemporaryDirectory() as tmp_dir:
            destination = Path(tmp_dir) / "candidate.fits.gz"
            with patch(
                "iris_solar_uv_data.remote_archive.urlopen",
                side_effect=[FakeResponse(), FakeResponse(), FakeResponse()],
            ):
                with self.assertRaises(RemoteArchiveUnavailableError):
                    _download_file("https://example.com/candidate.fits.gz", destination, overwrite=True)

            self.assertFalse(destination.exists())
            self.assertFalse((destination.parent / (destination.name + ".part")).exists())

    def test_retries_incomplete_download_then_succeeds(self) -> None:
        class IncompleteResponse:
            headers = {"Content-Length": "10"}

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def read(self, _size: int) -> bytes:
                if getattr(self, "_consumed", False):
                    return b""
                self._consumed = True
                return b"12345"

        class CompleteResponse:
            headers = {"Content-Length": "10"}

            def __enter__(self):
                return self

            def __exit__(self, exc_type, exc, tb):
                return False

            def read(self, _size: int) -> bytes:
                if getattr(self, "_consumed", False):
                    return b""
                self._consumed = True
                return b"1234567890"

        with tempfile.TemporaryDirectory() as tmp_dir:
            destination = Path(tmp_dir) / "candidate.fits.gz"
            with patch(
                "iris_solar_uv_data.remote_archive.urlopen",
                side_effect=[IncompleteResponse(), CompleteResponse()],
            ):
                _download_file("https://example.com/candidate.fits.gz", destination, overwrite=True)

            self.assertTrue(destination.exists())
            self.assertEqual(destination.read_bytes(), b"1234567890")

    def test_download_observation_uses_obs_dir_target_directory(self) -> None:
        obs_dir = "20130903_062635_4000005156"
        filename = "iris_l2_20130903_062635_4000005156_SJI_1400_t000.fits.gz"
        with tempfile.TemporaryDirectory() as tmp_dir:
            with patch(
                "iris_solar_uv_data.remote_archive.list_observation_files",
                return_value=([filename], "https://example.com/2013/09/03/20130903_062635_4000005156/"),
            ):
                with patch("iris_solar_uv_data.remote_archive._download_file") as download_file:
                    target_dir, downloaded = download_observation(
                        obs_dir=obs_dir,
                        destination_root=Path(tmp_dir),
                        archive_roots=["https://example.com/"],
                        sji_channels=["1400"],
                        include_raster=False,
                        include_sdo=False,
                        overwrite=True,
                    )

        self.assertEqual(target_dir, Path(tmp_dir) / obs_dir)
        self.assertEqual(downloaded, [str(Path(tmp_dir) / obs_dir / filename)])
        download_file.assert_called_once()


if __name__ == "__main__":
    unittest.main()
