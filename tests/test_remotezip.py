import dataclasses
import io
import sys
import unittest
import zipfile
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "generator"))

from legacyforge.remotezip import RemoteZip, RemoteZipError


class MemoryCache:
    def __init__(self, data: bytes):
        self.data = data

    def get_tail(self, url: str, length: int = 64 * 1024, *, key=None):
        return self.data[-length:], len(self.data)

    def get_range(self, url: str, start: int, end: int, *, key=None):
        return self.data[start:end + 1], len(self.data)


class RemoteZipTests(unittest.TestCase):
    def setUp(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            profile = zipfile.ZipInfo("install_profile.json", (2013, 5, 13, 22, 44, 34))
            archive.writestr(profile, '{"install": {}}')
            info = zipfile.ZipInfo("META-INF/MANIFEST.MF", (2013, 5, 13, 22, 45, 0))
            archive.writestr(info, "Manifest-Version: 1.0\n")
            data = zipfile.ZipInfo("example/Data.class", (2013, 5, 13, 22, 46, 0))
            archive.writestr(data, b"\xca\xfe\xba\xbe")
        self.data = buffer.getvalue()
        self.archive = RemoteZip("https://example.invalid/archive.jar", MemoryCache(self.data))

    def test_directory(self):
        self.assertEqual(
            set(self.archive.names()),
            {"install_profile.json", "META-INF/MANIFEST.MF", "example/Data.class"},
        )
        self.assertEqual(self.archive.total_size, len(self.data))

    def test_read(self):
        self.assertEqual(self.archive.read("install_profile.json"), b'{"install": {}}')
        self.assertEqual(self.archive.read("example/Data.class"), b"\xca\xfe\xba\xbe")

    def test_metadata(self):
        self.assertTrue(self.archive.has_meta_inf())
        self.assertEqual(self.archive.latest_timestamp().isoformat(), "2013-05-13T22:46:00+00:00")

    def test_missing_member(self):
        with self.assertRaises(KeyError):
            self.archive.read("missing")

    def test_large_comment_is_found(self):
        buffer = io.BytesIO()
        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as archive:
            archive.writestr("readme.txt", "hello")
            archive.comment = b"x" * 70000
        archive = RemoteZip("https://example.invalid/commented.zip", MemoryCache(buffer.getvalue()))
        self.assertEqual(archive.names(), ["readme.txt"])

    def test_decompression_limit_cannot_be_bypassed_by_header(self):
        name = "example/Data.class"
        self.archive.entries[name] = dataclasses.replace(self.archive.entries[name], uncompressed_size=1)
        with self.assertRaises(RemoteZipError):
            self.archive.read(name, limit=1)


if __name__ == "__main__":
    unittest.main()
