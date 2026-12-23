"""Offline regression tests for a fresh profile."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import httpx
from library import Library
from metadata import Metadata


class PublicBuild(unittest.TestCase):
    def setUp(self):
        temp = TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.lib = Library(self.root / "state")
        self.addCleanup(self.lib.close)

    @patch("library.thumbnail", return_value="")
    @patch("library.probe", return_value=90)
    def test_scan_is_idempotent(self, probe, thumbnail):
        self.assertEqual(self.lib.titles(), [])
        folder = self.root / "Series"
        folder.mkdir()
        (folder / "Demo.S01E01.mkv").write_bytes(b"fixture")
        title = self.lib.create_title("Demo")
        self.lib.add_folder(title, folder, 1)
        self.lib.scan(force=True)
        ids = [item["id"] for item in self.lib.episodes(title)]
        self.assertEqual(len(ids), 1)
        self.lib.scan(force=True)
        self.assertEqual(ids, [item["id"] for item in self.lib.episodes(title)])

    def test_movie_lookup_without_credentials(self):
        def reply(request):
            self.assertEqual(request.url.host, "itunes.apple.com")
            self.assertNotIn("authorization", request.headers)
            return httpx.Response(200, json={"results": [
                {"trackId": 1, "kind": "feature-movie", "trackName": "Example"}
            ]})
        with httpx.Client(transport=httpx.MockTransport(reply)) as client:
            results = Metadata(self.lib, client).search("Example", "movie")
        self.assertEqual(results[0]["name"], "Example")
