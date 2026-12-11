import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "generator"))

from legacyforge.overrides import OverrideError, Overrides


class OverridesTests(unittest.TestCase):
    def test_early_1_3_2_builds_target_1_3_1(self):
        overrides = Overrides.load(Path(__file__).resolve().parents[1] / "overrides")
        self.assertEqual(overrides.effective_minecraft("1.3.2-4.0.0.172", "1.3.2"), "1.3.1")
        self.assertEqual(overrides.effective_minecraft("1.3.2-4.0.0.188", "1.3.2"), "1.3.2")

    def test_manifest_operations_are_declarative(self):
        overrides = Overrides.from_list(
            [
                {
                    "id": "test-set",
                    "version": "1.7.10-10.13.4.1614-1.7.10",
                    "op": "set",
                    "path": "java.majorVersion",
                    "value": 7,
                    "reason": "test",
                    "source": "https://example.invalid/source",
                },
                {
                    "id": "test-libraries",
                    "version": "1.7.10-10.13.4.1614-1.7.10",
                    "op": "addLibraries",
                    "libraries": [{"name": "example:test:1", "url": "https://example.invalid/", "download": "https://example.invalid/test.jar"}],
                    "reason": "test",
                    "source": "https://example.invalid/source",
                },
                {
                    "id": "test-jar-mod",
                    "version": "1.7.10-10.13.4.1614-1.7.10",
                    "op": "addJarMods",
                    "jarMods": [{"name": "example:test:1"}],
                    "reason": "test",
                    "source": "https://example.invalid/source",
                },
            ]
        )
        manifest = {
            "mavenVersion": "1.7.10-10.13.4.1614-1.7.10",
            "java": {"majorVersion": 8},
            "libraries": [],
            "provenance": {"overrides": []},
        }
        result = overrides.apply(manifest)
        self.assertEqual(result["java"]["majorVersion"], 7)
        self.assertEqual(len(result["libraries"]), 1)
        self.assertEqual(len(result["jarMods"]), 1)
        self.assertEqual(result["provenance"]["overrides"], ["test-set", "test-libraries", "test-jar-mod"])

    def test_duplicate_ids_are_rejected(self):
        operation = {
            "id": "duplicate",
            "version": "1.7.10-10.13.4.1614-1.7.10",
            "op": "remove",
            "path": "mainClass",
            "reason": "test",
            "source": "https://example.invalid/source",
        }
        with self.assertRaises(OverrideError):
            Overrides.from_list([operation, operation])


if __name__ == "__main__":
    unittest.main()
