import argparse
import concurrent.futures
import dataclasses
import json
import sys
from pathlib import Path

from . import index, jsonio, net, validate
from .artifacts import ArtifactError, ForgeArtifacts
from .discovery import Sources, discover_forge_versions, discover_minecraft_releases, discover_promotions
from .fml import FmlCatalogue, FmlError
from .forge import ForgeVersion, in_scope
from .minecraft import MinecraftSource
from .normalize import IncompleteMetadata, MetadataError, Normalizer, UnavailableMetadata
from .overrides import OverrideError, Overrides
from .remotezip import RemoteZipError

ARTIFACT_KEYS = ("installer", "libraries", "fmlLibraries", "jarMods")


class IntegrityError(RuntimeError):
    pass


def generate(args: argparse.Namespace) -> int:
    root = Path(args.root).resolve()
    meta = (root / args.meta).resolve()
    cache = net.Cache((root / args.cache).resolve())
    sources = Sources.load(root / "upstream" / "sources.json")
    overrides = Overrides.load(root / "overrides")
    fml = FmlCatalogue.load(root / "overrides" / "fml" / "libraries.json", cache)

    versions = discover_forge_versions(cache, sources)
    promotions = discover_promotions(cache, sources)
    releases = discover_minecraft_releases(cache, sources)
    minecraft = MinecraftSource(cache, releases, sources)
    for entry in releases.values():
        if in_scope(entry["id"]):
            minecraft.version_json(entry["id"])
    normalizer = Normalizer(minecraft, fml, cache, sources)

    selected = _select(versions, args.only)
    manifests: list[tuple[ForgeVersion, dict]] = []
    discovered: list[dict] = []
    integrity: list[str] = []
    removals: list[Path] = []
    versions_dir = meta / "net.minecraftforge" / "versions"

    with concurrent.futures.ThreadPoolExecutor(max_workers=args.jobs) as executor:
        futures = {
            executor.submit(_process_version, version, overrides, normalizer, cache, sources): version
            for version in selected
        }
        for future in concurrent.futures.as_completed(futures):
            version = futures[future]
            manifest, error, kind = future.result()
            if manifest is None:
                discovered.append(
                    {
                        "version": version.release,
                        "mavenVersion": version.maven_version,
                        "minecraft": overrides.effective_minecraft(version.maven_version, version.minecraft),
                        "status": kind,
                        "reason": error,
                    }
                )
                old_path = versions_dir / f"{version.maven_version}.json"
                if old_path.exists():
                    removals.append(old_path)
                _log(f"skip {version.maven_version}: {error}")
                continue
            changes = _artifact_changes(versions_dir / f"{version.maven_version}.json", manifest)
            integrity.extend(changes)
            manifests.append((version, manifest))
            _log(f"ok {version.maven_version} ({manifest['installMethod']})")

    dry_run = args.dry_run or bool(args.only)
    if dry_run:
        for path in removals:
            _log(f"would remove existing manifest: {path}")
        for message in integrity:
            _log(message)
    else:
        if removals and not args.accept_removals:
            for path in removals:
                _log(f"refusing to remove existing manifest: {path}")
            raise IntegrityError("existing manifests would be removed; pass --accept-removals")
        if integrity and not args.accept_artifact_changes:
            for message in integrity:
                _log(message)
            raise IntegrityError("registered artifact hashes changed; pass --accept-artifact-changes after review")

    global_document = index.global_index()
    component_document = index.component_index(manifests, discovered, promotions)
    if dry_run:
        label = "diagnostic mode (--only)" if args.only and not args.dry_run else "dry run"
        _log(f"{label}: {len(manifests)} manifests, {len(discovered)} discovered; nothing written")
        return 0

    changed = 0
    for version, manifest in manifests:
        path = versions_dir / f"{version.maven_version}.json"
        if jsonio.write_if_changed(path, jsonio.dump(manifest)):
            changed += 1
    for path in removals:
        path.unlink()
        changed += 1
    changed += jsonio.write_if_changed(meta / "index.json", jsonio.dump(global_document))
    changed += jsonio.write_if_changed(
        meta / "net.minecraftforge" / "index.json", jsonio.dump(component_document)
    )
    (meta / ".nojekyll").touch(exist_ok=True)
    _log(f"wrote {changed} changed files ({len(manifests)} manifests, {len(discovered)} discovered)")

    result = validate.validate_repository(meta, root / "schemas", overrides)
    if not result.ok:
        for message in result.errors:
            _log(message)
        return 1
    _log("validation passed")
    return 0


def _process_version(
    version: ForgeVersion,
    overrides: Overrides,
    normalizer: Normalizer,
    cache: net.Cache,
    sources: Sources,
) -> tuple[dict | None, str | None, str | None]:
    effective = overrides.effective_minecraft(version.maven_version, version.minecraft)
    if effective != version.minecraft:
        version = dataclasses.replace(version, minecraft=effective)
    try:
        artifacts = ForgeArtifacts(version, cache, sources)
        manifest = normalizer.build(version, artifacts)
        manifest = overrides.apply(manifest)
        return manifest, None, None
    except UnavailableMetadata as error:
        return None, str(error), "artifact-missing"
    except IncompleteMetadata as error:
        return None, str(error), "incomplete"
    except (MetadataError, ArtifactError, FmlError, RemoteZipError, net.DownloadError, ValueError, KeyError) as error:
        return None, str(error), "error"


def _select(versions: list[ForgeVersion], only: list[str]) -> list[ForgeVersion]:
    if not only:
        return versions
    wanted = set(only)
    return [version for version in versions if version.maven_version in wanted or version.release in wanted]


def _artifact_changes(path: Path, manifest: dict) -> list[str]:
    if not path.exists():
        return []
    old = json.loads(path.read_text(encoding="utf-8"))
    old_artifacts = _artifacts(old)
    new_artifacts = _artifacts(manifest)
    changes = []
    for name, old_hash in old_artifacts.items():
        new_hash = new_artifacts.get(name)
        if old_hash and new_hash != old_hash:
            changes.append(f"{path}: artifact {name} hash changed from {old_hash} to {new_hash}")
    return changes


def _artifacts(manifest: dict) -> dict[str, str | None]:
    result = {}
    for key in ARTIFACT_KEYS:
        value = manifest.get(key)
        entries = value if isinstance(value, list) else [value] if isinstance(value, dict) else []
        for artifact in entries:
            if isinstance(artifact, dict):
                name = artifact.get("name") or artifact.get("download")
                if name:
                    result[name] = artifact.get("sha1")
    return result


def _log(message: str) -> None:
    print(message, file=sys.stderr, flush=True)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="legacyforge generate")
    parser.add_argument("--root", default=".")
    parser.add_argument("--meta", default="meta")
    parser.add_argument("--cache", default=".cache")
    parser.add_argument("--jobs", type=int, default=6)
    parser.add_argument("--only", action="append", default=[], help="process selected versions; implies --dry-run")
    parser.add_argument("--dry-run", action="store_true")
    parser.add_argument("--accept-artifact-changes", action="store_true")
    parser.add_argument("--accept-removals", action="store_true")
    args = parser.parse_args(argv)
    try:
        return generate(args)
    except (IntegrityError, OverrideError) as error:
        _log(str(error))
        return 2
