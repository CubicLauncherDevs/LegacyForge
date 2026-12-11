import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "generator"))

from legacyforge import validate
from legacyforge.overrides import Overrides


ROOT = Path(__file__).resolve().parents[1]


class RepositoryTests(unittest.TestCase):
    def test_committed_metadata_is_valid(self):
        if not (ROOT / "meta" / "index.json").is_file():
            self.skipTest("metadata has not been generated")
        result = validate.validate_repository(ROOT / "meta", ROOT / "schemas", Overrides.load(ROOT / "overrides"))
        self.assertEqual(result.errors, [])


if __name__ == "__main__":
    unittest.main()
