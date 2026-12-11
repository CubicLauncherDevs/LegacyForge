import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "generator"))

from legacyforge import schema


class SchemaTests(unittest.TestCase):
    def test_local_ref(self):
        document = {"type": "array", "items": {"$ref": "#/$defs/value"}, "$defs": {"value": {"type": "string"}}}
        self.assertEqual(schema.validate(["a"], document), [])
        self.assertTrue(schema.validate([1], document))

    def test_required_and_additional_properties(self):
        document = {
            "type": "object",
            "required": ["name"],
            "additionalProperties": False,
            "properties": {"name": {"type": "string", "minLength": 1}},
        }
        self.assertEqual(schema.validate({"name": "x"}, document), [])
        self.assertTrue(schema.validate({}, document))
        self.assertTrue(schema.validate({"name": "x", "extra": True}, document))

    def test_pattern_and_enum(self):
        document = {"type": "string", "enum": ["a", "b"], "pattern": "^[ab]$"}
        self.assertEqual(schema.validate("a", document), [])
        self.assertTrue(schema.validate("c", document))

    def test_schemas_load(self):
        for name in ("index", "component", "manifest"):
            path = Path(__file__).resolve().parents[1] / "schemas" / f"{name}.schema.json"
            self.assertIsInstance(schema.validate({}, __import__("json").loads(path.read_text())), list)


if __name__ == "__main__":
    unittest.main()
