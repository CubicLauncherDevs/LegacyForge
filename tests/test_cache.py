import sys
import tempfile
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "generator"))

from legacyforge import atomic, net


class CacheTests(unittest.TestCase):
    def test_range_cache_is_keyed_by_namespace(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = net.Cache(Path(directory))
            with mock.patch.object(
                net, "fetch_range", side_effect=[(b"first", 10), (b"second", 10)]
            ) as fetch:
                self.assertEqual(cache.get_range("https://example.invalid/a.jar", 0, 4, key="a" * 40), (b"first", 10))
                self.assertEqual(cache.get_range("https://example.invalid/a.jar", 0, 4, key="a" * 40), (b"first", 10))
                self.assertEqual(cache.get_range("https://example.invalid/a.jar", 0, 4, key="b" * 40), (b"second", 10))
            self.assertEqual(fetch.call_count, 2)

    def test_tail_cache_is_keyed_by_namespace(self):
        with tempfile.TemporaryDirectory() as directory:
            cache = net.Cache(Path(directory))
            with mock.patch.object(
                net, "fetch_range", side_effect=[(b"one", 3), (b"two", 3)]
            ) as fetch:
                self.assertEqual(cache.get_tail("https://example.invalid/a.jar", 3, key="one"), (b"one", 3))
                self.assertEqual(cache.get_tail("https://example.invalid/a.jar", 3, key="two"), (b"two", 3))
            self.assertEqual(fetch.call_count, 2)


class AtomicWriteTests(unittest.TestCase):
    def test_write_replaces_content_without_leaving_temporary_files(self):
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "nested" / "file.bin"
            atomic.write_bytes(path, b"hello")
            atomic.write_bytes(path, b"world")
            self.assertEqual(path.read_bytes(), b"world")
            self.assertEqual([item.name for item in path.parent.iterdir()], ["file.bin"])


if __name__ == "__main__":
    unittest.main()
