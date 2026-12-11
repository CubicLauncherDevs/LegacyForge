import copy
import json
from pathlib import Path

OPERATIONS = {
    "set",
    "remove",
    "append",
    "addLibraries",
    "removeLibraries",
    "replaceLibraries",
    "addJarMods",
    "removeJarMods",
    "setMinecraft",
}


class OverrideError(RuntimeError):
    pass


class Overrides:
    def __init__(self, operations: list[dict]):
        self._operations = operations
        self._by_version: dict[str, list[dict]] = {}
        seen: set[str] = set()
        for operation in operations:
            if operation["id"] in seen:
                raise OverrideError(f"duplicate override id {operation['id']}")
            seen.add(operation["id"])
            for version in operation["versions"]:
                self._by_version.setdefault(version, []).append(operation)

    @classmethod
    def load(cls, directory: Path) -> "Overrides":
        operations: list[dict] = []
        seen: set[str] = set()
        if directory.is_dir():
            for path in sorted(directory.glob("*.json")):
                loaded = load_file(path)
                for operation in loaded:
                    if operation["id"] in seen:
                        raise OverrideError(f"{path}: duplicate override id {operation['id']}")
                    seen.add(operation["id"])
                operations.extend(loaded)
        return cls(operations)

    @classmethod
    def from_list(cls, operations: list[dict]) -> "Overrides":
        return cls([_normalise(operation, None) for operation in operations])

    def applies_to(self, version: str) -> bool:
        return version in self._by_version

    def effective_minecraft(self, version: str, default: str) -> str:
        result = default
        for operation in self._by_version.get(version, []):
            if operation["op"] == "setMinecraft":
                result = operation["value"]
            elif operation["op"] == "set" and operation["path"] == "minecraft":
                result = operation["value"]
        return result

    def apply(self, manifest: dict) -> dict:
        result = copy.deepcopy(manifest)
        applied = list(result.get("provenance", {}).get("overrides", []))
        for operation in self._by_version.get(result["mavenVersion"], []):
            _apply_operation(result, operation)
            applied.append(operation["id"])
        if applied:
            result.setdefault("provenance", {})["overrides"] = applied
        return result


def load_file(path: Path) -> list[dict]:
    document = json.loads(path.read_text(encoding="utf-8"))
    if not isinstance(document, dict) or not isinstance(document.get("overrides"), list):
        raise OverrideError(f"{path}: expected an 'overrides' list")
    return [_normalise(operation, path) for operation in document["overrides"]]


def _normalise(operation: dict, path: Path | None) -> dict:
    if not isinstance(operation, dict):
        raise OverrideError(f"{path}: override must be an object")
    location = str(path) if path else "<memory>"
    for key in ("id", "op", "reason", "source"):
        if not operation.get(key):
            raise OverrideError(f"{location}: override missing {key}")
    if operation["op"] not in OPERATIONS:
        raise OverrideError(f"{location}: unknown operation {operation['op']}")
    if "versions" in operation:
        versions = operation["versions"]
    elif "version" in operation:
        versions = [operation["version"]]
    else:
        raise OverrideError(f"{location}: override missing version selector")
    if not isinstance(versions, list) or not versions or not all(isinstance(item, str) for item in versions):
        raise OverrideError(f"{location}: invalid version selector")
    result = dict(operation)
    result["versions"] = versions
    _validate_operation(result, location)
    return result


def _validate_operation(operation: dict, location: str) -> None:
    op = operation["op"]
    if op in ("set", "remove"):
        if not operation.get("path"):
            raise OverrideError(f"{location}: {op} requires a path")
    if op == "set" and "value" not in operation:
        raise OverrideError(f"{location}: set requires a value")
    if op == "append" and not isinstance(operation.get("values"), list):
        raise OverrideError(f"{location}: append requires a values list")
    if op in ("addLibraries", "replaceLibraries") and not isinstance(operation.get("libraries"), list):
        raise OverrideError(f"{location}: {op} requires a libraries list")
    if op in ("removeLibraries", "removeJarMods") and not isinstance(operation.get("names"), list):
        raise OverrideError(f"{location}: {op} requires a names list")
    if op == "addJarMods" and not isinstance(operation.get("jarMods"), list):
        raise OverrideError(f"{location}: addJarMods requires a jarMods list")
    if op == "setMinecraft" and not isinstance(operation.get("value"), str):
        raise OverrideError(f"{location}: setMinecraft requires a string value")


def _apply_operation(manifest: dict, operation: dict) -> None:
    op = operation["op"]
    if op == "set":
        _set_path(manifest, operation["path"], copy.deepcopy(operation["value"]))
    elif op == "remove":
        _remove_path(manifest, operation["path"])
    elif op == "append":
        target = _get_path(manifest, operation["path"], [])
        if not isinstance(target, list):
            raise OverrideError(f"{operation['id']}: append target is not a list")
        for value in operation["values"]:
            if value not in target:
                target.append(copy.deepcopy(value))
    elif op == "addLibraries":
        libraries = manifest.setdefault("libraries", [])
        for library in operation["libraries"]:
            if not any(existing.get("name") == library.get("name") for existing in libraries):
                libraries.append(copy.deepcopy(library))
    elif op == "removeLibraries":
        removed = set(operation["names"])
        manifest["libraries"] = [
            library for library in manifest.get("libraries", []) if library.get("name") not in removed
        ]
    elif op == "replaceLibraries":
        libraries = manifest.setdefault("libraries", [])
        for replacement in operation["libraries"]:
            for index, existing in enumerate(libraries):
                if existing.get("name") == replacement.get("name"):
                    libraries[index] = copy.deepcopy(replacement)
                    break
            else:
                libraries.append(copy.deepcopy(replacement))
    elif op == "addJarMods":
        jar_mods = manifest.setdefault("jarMods", [])
        existing_names = {item.get("name") for item in jar_mods}
        for item in operation["jarMods"]:
            if item.get("name") not in existing_names:
                jar_mods.append(copy.deepcopy(item))
    elif op == "removeJarMods":
        removed = set(operation["names"])
        manifest["jarMods"] = [item for item in manifest.get("jarMods", []) if item.get("name") not in removed]
    elif op == "setMinecraft":
        manifest["minecraft"] = operation["value"]
        for requirement in manifest.setdefault("requires", []):
            if requirement.get("uid") == "net.minecraft":
                requirement["equals"] = operation["value"]
                break


def _get_path(document: dict, path: str, default=None):
    current = document
    for part in path.split("."):
        if not isinstance(current, dict) or part not in current:
            return default
        current = current[part]
    return current


def _set_path(document: dict, path: str, value) -> None:
    parts = path.split(".")
    current = document
    for part in parts[:-1]:
        current = current.setdefault(part, {})
    current[parts[-1]] = value


def _remove_path(document: dict, path: str) -> None:
    parts = path.split(".")
    current = document
    for part in parts[:-1]:
        if not isinstance(current, dict) or part not in current:
            return
        current = current[part]
    if isinstance(current, dict):
        current.pop(parts[-1], None)
