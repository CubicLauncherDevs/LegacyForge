import hashlib
import json
import re
from pathlib import Path

from . import jsonio, schema
from .forge import COMPONENT_UID, in_scope, parse_version

SHA1 = re.compile(r"^[0-9a-f]{40}$")
SHA256 = re.compile(r"^[0-9a-f]{64}$")


class ValidationResult:
    def __init__(self):
        self.errors: list[str] = []

    def add(self, message: str) -> None:
        self.errors.append(message)

    @property
    def ok(self) -> bool:
        return not self.errors


def load_schemas(directory: Path) -> dict[str, dict]:
    return {
        name: json.loads((directory / f"{name}.schema.json").read_text(encoding="utf-8"))
        for name in ("index", "component", "manifest")
    }


def validate_repository(meta: Path, schemas_dir: Path, overrides=None) -> ValidationResult:
    result = ValidationResult()
    schemas = load_schemas(schemas_dir)
    global_path = meta / "index.json"
    if not global_path.is_file():
        result.add(f"{global_path}: missing global index")
        return result
    global_index = _load_json(global_path, result, schemas["index"], "global index")
    if global_index is None:
        return result
    component_uid = None
    component_index_path = None
    for component in global_index.get("components", []):
        if component.get("uid") == COMPONENT_UID:
            component_uid = component["uid"]
            component_index_path = meta / component["index"]
    if component_uid is None or component_index_path is None:
        result.add("global index: net.minecraftforge component is missing")
        return result
    if not component_index_path.is_file():
        result.add(f"{component_index_path}: missing component index")
        return result
    component_data = _load_json(component_index_path, result, schemas["component"], "component index")
    if component_data is None:
        return result
    if component_data.get("uid") != component_uid:
        result.add("component index: uid mismatch")
    versions_dir = component_index_path.parent / "versions"
    referenced = set()
    seen_versions = set()
    seen_maven = set()
    for entry in component_data.get("versions", []):
        version = entry.get("mavenVersion", "")
        if version in seen_maven:
            result.add(f"component index: duplicate maven version {version}")
        seen_maven.add(version)
        if entry.get("version") in seen_versions:
            result.add(f"component index: duplicate version {entry.get('version')}")
        seen_versions.add(entry.get("version"))
        path = component_index_path.parent / entry.get("path", "")
        if not _safe_relative(entry.get("path", "")):
            result.add(f"component index: unsafe manifest path {entry.get('path')}")
            continue
        referenced.add(path)
        if not path.is_file():
            result.add(f"{path}: manifest does not exist")
            continue
        manifest = _load_json(path, result, schemas["manifest"], str(path))
        if manifest is None:
            continue
        _validate_manifest(path, manifest, entry, result, overrides)
    if versions_dir.is_dir():
        for path in sorted(versions_dir.glob("*.json")):
            if path not in referenced:
                result.add(f"{path}: orphan manifest is not referenced by the index")
    for entry in component_data.get("discovered", []):
        if not in_scope(entry.get("minecraft", "")):
            result.add(f"component index: discovered version outside scope {entry.get('mavenVersion')}")
        if entry.get("mavenVersion") in seen_maven:
            result.add(f"component index: discovered version also has a manifest {entry.get('mavenVersion')}")
    return result



def _load_json(path: Path, result: ValidationResult, validation_schema: dict, label: str):
    try:
        text = path.read_text(encoding="utf-8")
    except OSError as error:
        result.add(f"{path}: {error}")
        return None
    try:
        document = json.loads(text)
    except json.JSONDecodeError as error:
        result.add(f"{path}: invalid JSON: {error}")
        return None
    for error in schema.validate(document, validation_schema):
        result.add(f"{path}: {error}")
    if jsonio.dump(document) != text:
        result.add(f"{path}: file is not deterministically formatted")
    if "http://" in text:
        result.add(f"{path}: contains an insecure HTTP URI")
    return document


def _validate_manifest(path: Path, manifest: dict, entry: dict, result: ValidationResult, overrides=None) -> None:
    try:
        parsed = parse_version(manifest["mavenVersion"])
    except (ValueError, KeyError) as error:
        result.add(f"{path}: invalid mavenVersion: {error}")
        return
    if parsed.release != manifest.get("version"):
        result.add(f"{path}: version does not match mavenVersion")
    expected_minecraft = (
        overrides.effective_minecraft(manifest.get("mavenVersion", ""), parsed.minecraft)
        if overrides is not None
        else parsed.minecraft
    )
    if expected_minecraft != manifest.get("minecraft"):
        result.add(f"{path}: minecraft does not match mavenVersion or a declared override")
    if not in_scope(manifest.get("minecraft", "")):
        result.add(f"{path}: Minecraft version is outside the supported range")
    for key in ("version", "mavenVersion", "minecraft", "installMethod", "releaseTime"):
        if manifest.get(key) != entry.get(key):
            result.add(f"{path}: index field {key} does not match manifest")
    if entry.get("path") != f"versions/{manifest.get('mavenVersion')}.json":
        result.add(f"{path}: index path does not match the manifest mavenVersion")
    content = path.read_bytes()
    if entry.get("size") != len(content):
        result.add(f"{path}: index size does not match manifest")
    if entry.get("sha256") != hashlib.sha256(content).hexdigest():
        result.add(f"{path}: index sha256 does not match manifest")
    requirements = manifest.get("requires", [])
    if len(requirements) != 1 or requirements[0].get("uid") != "net.minecraft":
        result.add(f"{path}: manifest must require net.minecraft")
    elif requirements[0].get("equals") != manifest.get("minecraft"):
        result.add(f"{path}: net.minecraft requirement does not match minecraft")
    method = manifest.get("installMethod")
    if method == "jar-mod" and not manifest.get("jarMods"):
        result.add(f"{path}: jar-mod manifest has no jar mods")
    if method == "installer" and not manifest.get("installer"):
        result.add(f"{path}: installer manifest has no installer artifact")
    for artifact in _artifacts(manifest):
        if not isinstance(artifact, dict):
            result.add(f"{path}: invalid artifact")
            continue
        if not artifact.get("sha1"):
            result.add(f"{path}: missing sha1 for {artifact.get('name')}")
        elif not SHA1.match(artifact["sha1"]):
            result.add(f"{path}: invalid sha1 for {artifact.get('name')}")
        if artifact.get("sha256") is not None and not SHA256.match(artifact["sha256"]):
            result.add(f"{path}: invalid sha256 for {artifact.get('name')}")
        if not str(artifact.get("download", "")).startswith("https://"):
            result.add(f"{path}: insecure or missing download URL for {artifact.get('name')}")
    provenance = manifest.get("provenance", {})
    if not provenance.get("sources"):
        result.add(f"{path}: manifest has no provenance sources")


def _artifacts(manifest: dict):
    for key in ("installer",):
        if manifest.get(key):
            yield manifest[key]
    for key in ("libraries", "fmlLibraries", "jarMods"):
        for artifact in manifest.get(key, []):
            yield artifact


def _safe_relative(value: str) -> bool:
    path = Path(value)
    return bool(value) and not path.is_absolute() and ".." not in path.parts
