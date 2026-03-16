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
            with patch("iris_solar_uv_data.remote_archive.urlopen", return_value=FakeResponse()):
                with self.assertRaises(RemoteArchiveUnavailableError):
                    _download_file("https://example.com/candidate.fits.gz", destination, overwrite=True)

            self.assertFalse(destination.exists())
            self.assertFalse((destination.parent / (destination.name + ".part")).exists())


if __name__ == "__main__":
    unittest.main()
