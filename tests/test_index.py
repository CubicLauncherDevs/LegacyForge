import hashlib
import json
import sys
import tempfile
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "generator"))

from legacyforge import index, jsonio
from legacyforge.forge import parse_version
from legacyforge.generate import _artifact_changes


class IndexTests(unittest.TestCase):
    def test_component_index_checksum_and_path(self):
        version = parse_version("1.7.10-10.13.4.1614-1.7.10")
        manifest = {
            "mavenVersion": version.maven_version,
            "minecraft": "1.7.10",
            "releaseTime": "2015-12-10T00:05:37-05:00",
            "installMethod": "installer",
            "compatibility": {"metadata": "complete", "launchTested": False},
        }
        result = index.component_index([(version, manifest)], [], {"1.7.10": {"recommended": "10.13.4.1614", "latest": "10.13.4.1614"}})
        entry = result["versions"][0]
        self.assertEqual(entry["path"], "versions/1.7.10-10.13.4.1614-1.7.10.json")
        self.assertTrue(entry["recommended"])
        self.assertTrue(entry["latest"])
        content = jsonio.dump(manifest).encode("utf-8")
        self.assertEqual(entry["sha256"], hashlib.sha256(content).hexdigest())
        self.assertEqual(entry["size"], len(content))

    def test_deterministic_serialization(self):
        value = {"b": 1, "a": [2, 3], "nested": {"z": True, "y": None}}
        content = jsonio.dump(value)
        self.assertEqual(content, jsonio.dump(json.loads(content)))

    def test_artifact_change_detection(self):
        version = parse_version("1.4.7-6.6.2.534")
        old = {
            "installMethod": "jar-mod",
            "jarMods": [{"name": "net.minecraftforge:forge:1.4.7-6.6.2.534:universal:zip", "sha1": "a" * 40}],
        }
        new = json.loads(json.dumps(old))
        new["jarMods"][0]["sha1"] = "b" * 40
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / f"{version.maven_version}.json"
            path.write_text(jsonio.dump(old), encoding="utf-8")
            changes = _artifact_changes(path, new)
        self.assertEqual(len(changes), 1)
        self.assertIn("hash changed", changes[0])


if __name__ == "__main__":
    unittest.main()
