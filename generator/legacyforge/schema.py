import re

TYPES = {
    "object": dict,
    "array": list,
    "string": str,
    "number": (int, float),
    "integer": int,
    "boolean": bool,
    "null": type(None),
}


class SchemaError(RuntimeError):
    pass


def validate(instance, schema: dict, path: str = "$", root: dict | None = None) -> list[str]:
    if root is None:
        root = schema
    errors: list[str] = []
    schema = _resolve(schema, root)
    if "oneOf" in schema:
        matches = [candidate for candidate in schema["oneOf"] if not validate(instance, candidate, path, root)]
        if len(matches) != 1:
            errors.append(f"{path}: does not match exactly one allowed schema")
        return errors
    if "anyOf" in schema:
        if not any(not validate(instance, candidate, path, root) for candidate in schema["anyOf"]):
            errors.append(f"{path}: does not match any allowed schema")
        return errors
    if "allOf" in schema:
        for candidate in schema["allOf"]:
            errors.extend(validate(instance, candidate, path, root))
    expected = schema.get("type")
    if expected:
        if isinstance(expected, list):
            if not any(_matches_type(instance, item) for item in expected):
                errors.append(f"{path}: expected {' or '.join(expected)}")
                return errors
        elif not _matches_type(instance, expected):
            errors.append(f"{path}: expected {expected}")
            return errors
    if "const" in schema and instance != schema["const"]:
        errors.append(f"{path}: expected constant {schema['const']!r}")
    if "enum" in schema and instance not in schema["enum"]:
        errors.append(f"{path}: value is not one of {schema['enum']}")
    if isinstance(instance, str):
        if "minLength" in schema and len(instance) < schema["minLength"]:
            errors.append(f"{path}: string is too short")
        pattern = schema.get("pattern")
        if pattern and re.search(pattern, instance) is None:
            errors.append(f"{path}: does not match {pattern}")
    if isinstance(instance, (int, float)) and not isinstance(instance, bool):
        if "minimum" in schema and instance < schema["minimum"]:
            errors.append(f"{path}: must be >= {schema['minimum']}")
    if isinstance(instance, list):
        if "minItems" in schema and len(instance) < schema["minItems"]:
            errors.append(f"{path}: needs at least {schema['minItems']} items")
        if schema.get("uniqueItems") and len({_freeze(item) for item in instance}) != len(instance):
            errors.append(f"{path}: items must be unique")
        item_schema = schema.get("items")
        if item_schema:
            for index, item in enumerate(instance):
                errors.extend(validate(item, item_schema, f"{path}[{index}]", root))
    if isinstance(instance, dict):
        for key in schema.get("required", []):
            if key not in instance:
                errors.append(f"{path}: missing required property {key}")
        properties = schema.get("properties", {})
        for key, value in instance.items():
            if key in properties:
                errors.extend(validate(value, properties[key], f"{path}.{key}", root))
                continue
            additional = schema.get("additionalProperties", True)
            if additional is False:
                errors.append(f"{path}: unexpected property {key}")
            elif isinstance(additional, dict):
                errors.extend(validate(value, additional, f"{path}.{key}", root))
    return errors


def _resolve(schema: dict, root: dict) -> dict:
    while "$ref" in schema:
        target = schema["$ref"]
        if not target.startswith("#/"):
            raise SchemaError(f"unsupported schema reference {target}")
        current = root
        for part in target[2:].split("/"):
            part = part.replace("~1", "/").replace("~0", "~")
            current = current[part]
        schema = current
    return schema


def _matches_type(instance, expected: str) -> bool:
    if expected not in TYPES:
        raise SchemaError(f"unsupported type {expected}")
    if expected == "integer":
        return isinstance(instance, int) and not isinstance(instance, bool)
    if expected == "number":
        return isinstance(instance, (int, float)) and not isinstance(instance, bool)
    if expected == "boolean":
        return isinstance(instance, bool)
    return isinstance(instance, TYPES[expected])


def _freeze(value):
    if isinstance(value, dict):
        return tuple(sorted((key, _freeze(item)) for key, item in value.items()))
    if isinstance(value, list):
        return tuple(_freeze(item) for item in value)
    return value
