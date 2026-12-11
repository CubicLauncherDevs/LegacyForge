import datetime
import re

from . import net
from .artifacts import Artifact, ForgeArtifacts
from .discovery import Sources
from .fml import FmlCatalogue, FmlError
from .forge import COMPONENT_UID, ForgeVersion, library_base
from .maven import parse_coordinate
from .minecraft import MinecraftSource, should_omit_library

LAUNCHWRAPPER_MAIN_CLASS = "net.minecraft.launchwrapper.Launch"
SHA1 = re.compile(r"^[0-9a-f]{40}$")
TZ_SUFFIX = re.compile(r"([+-]\d{2})(\d{2})$")


class MetadataError(RuntimeError):
    pass


class IncompleteMetadata(MetadataError):
    pass


class UnavailableMetadata(MetadataError):
    pass


class Normalizer:
    def __init__(self, minecraft: MinecraftSource, fml: FmlCatalogue, cache: net.Cache, sources: Sources):
        self.minecraft = minecraft
        self.fml = fml
        self.cache = cache
        self.sources = sources

    def build(self, version: ForgeVersion, artifacts: ForgeArtifacts) -> dict:
        installer = artifacts.installer()
        profile = artifacts.install_profile() if installer else None
        main = artifacts.main_candidate()
        if main is None:
            raise UnavailableMetadata("no universal or client artifact is available")
        if main.sha1 is None:
            raise IncompleteMetadata("main Forge artifact has no verifiable SHA-1 checksum")
        if installer is not None and installer.sha1 is None:
            raise IncompleteMetadata("installer artifact has no verifiable SHA-1 checksum")

        if installer and profile and main.extension == "jar":
            method = "installer"
        elif version.minecraft_key <= (1, 5, 2):
            method = "jar-mod"
        else:
            raise IncompleteMetadata("artifact is a library without launch metadata")

        if method == "installer":
            manifest = self._installer_manifest(version, artifacts, main, installer, profile)
        else:
            manifest = self._jar_mod_manifest(version, artifacts, main, installer, profile)
        manifest["compatibility"] = {"metadata": "complete", "launchTested": False}
        return manifest

    def _installer_manifest(
        self,
        version: ForgeVersion,
        artifacts: ForgeArtifacts,
        main: Artifact,
        installer: Artifact,
        profile: dict | None,
    ) -> dict:
        if not profile:
            raise IncompleteMetadata("installer has no install_profile.json")
        info = profile.get("versionInfo") or {}
        if main.size is None:
            raise IncompleteMetadata("main Forge artifact is unavailable")
        release_time = _profile_time(info)
        libraries = self._profile_libraries(version, info)
        libraries.append(_forge_library(main, role="forge"))
        manifest = self._base(version, release_time, "installer")
        manifest.update(_launch_fields(info))
        manifest["libraries"] = libraries
        manifest["installer"] = _installer(installer)
        manifest["provenance"] = self._provenance(version, artifacts, main, installer, info, derived=False)
        fml_libraries = self._extra_fml_libraries(version, libraries)
        if fml_libraries:
            manifest["fmlLibraries"] = fml_libraries
            _attach_fml_sources(manifest, fml_libraries)
        return manifest

    def _jar_mod_manifest(
        self,
        version: ForgeVersion,
        artifacts: ForgeArtifacts,
        main: Artifact,
        installer: Artifact | None,
        profile: dict | None,
    ) -> dict:
        archive = artifacts.archive(main)
        release_time = _zip_time(archive.latest_timestamp(), version.maven_version)
        manifest = self._base(version, release_time, "jar-mod")
        libraries: list[dict] = []
        if profile:
            info = profile.get("versionInfo") or {}
            libraries = self._profile_libraries(version, info)
            manifest.update(_launch_fields(info))
        manifest["libraries"] = libraries
        manifest["jarMods"] = [_jar_mod(main, archive.has_meta_inf())]
        if installer is not None:
            manifest["installer"] = _installer(installer)
        manifest["provenance"] = self._provenance(version, artifacts, main, installer, profile or {}, derived=True)
        fml_libraries = self._extra_fml_libraries(version, libraries)
        if fml_libraries:
            manifest["fmlLibraries"] = fml_libraries
            _attach_fml_sources(manifest, fml_libraries)
        return manifest

    def _base(self, version: ForgeVersion, release_time: str, method: str) -> dict:
        manifest = {
            "formatVersion": 1,
            "uid": COMPONENT_UID,
            "name": "Forge",
            "version": version.release,
            "mavenVersion": version.maven_version,
            "minecraft": version.minecraft,
            "releaseTime": release_time,
            "installMethod": method,
            "requires": [{"uid": "net.minecraft", "equals": version.minecraft}],
            "tweakers": [],
            "libraries": [],
            "provenance": {"sources": []},
        }
        if version.branch:
            manifest["branch"] = version.branch
        java = self.minecraft.java(version.minecraft)
        if java:
            manifest["java"] = java
        return manifest

    def _profile_libraries(self, version: ForgeVersion, info: dict) -> list[dict]:
        minecraft_libraries = self.minecraft.library_names(version.minecraft)
        result = []
        seen = set()
        for entry in info.get("libraries", []):
            name = entry.get("name")
            if not isinstance(name, str):
                continue
            try:
                coordinate = parse_coordinate(name)
            except ValueError:
                continue
            if coordinate.group == "net.minecraftforge" and coordinate.name in ("forge", "minecraftforge"):
                continue
            if should_omit_library(minecraft_libraries, name):
                continue
            library = self._library(coordinate, entry)
            if library["name"] in seen:
                continue
            seen.add(library["name"])
            result.append(library)
        return result

    def _library(self, coordinate, entry: dict) -> dict:
        base = entry.get("url")
        if not base:
            base = library_base(
                coordinate.group,
                maven_root=self.sources.forge_maven,
                libraries_root=self.sources.minecraft_libraries,
            )
        base = _https(base)
        if not base.endswith("/"):
            base += "/"
        download = f"{base}{coordinate.relative_path}"
        sha1 = _checksum(entry.get("checksums"))
        if sha1 is None:
            sidecar = self.cache.try_get_text(download + ".sha1", refresh=True)
            if sidecar and SHA1.match(sidecar.split()[0].lower()):
                sha1 = sidecar.split()[0].lower()
        return {
            "name": coordinate.coordinate,
            "url": base,
            "download": download,
            "sha1": sha1,
        }

    def _extra_fml_libraries(self, version: ForgeVersion, libraries: list[dict]) -> list[dict]:
        try:
            candidates = self.fml.libraries_for(version.minecraft)
        except FmlError as error:
            raise IncompleteMetadata(str(error)) from error
        existing = {library.get("name") for library in libraries}
        existing_filenames = {library.get("filename") for library in libraries}
        minecraft_libraries = self.minecraft.library_names(version.minecraft)
        result = []
        for library in candidates:
            if library["name"] in existing or library.get("filename") in existing_filenames:
                continue
            if ":" in library["name"] and library["name"] in minecraft_libraries:
                continue
            result.append(library)
        return result

    def _provenance(
        self,
        version: ForgeVersion,
        artifacts: ForgeArtifacts,
        main: Artifact,
        installer: Artifact | None,
        info: dict,
        *,
        derived: bool,
    ) -> dict:
        sources = [
            {
                "kind": "upstream",
                "url": self.sources.forge_version_meta.format(version=version.maven_version),
            },
            {"kind": "upstream", "url": main.url},
        ]
        if installer is not None:
            sources.append({"kind": "upstream", "url": installer.url})
        if derived:
            sources.append(
                {
                    "kind": "derived",
                    "note": "releaseTime is the latest timestamp in the artifact ZIP (UTC)",
                }
            )
        elif _profile_time(info):
            sources.append({"kind": "upstream", "note": "releaseTime from install_profile.json versionInfo.time"})
        return {"sources": sources, "overrides": []}


def _attach_fml_sources(manifest: dict, libraries: list[dict]) -> None:
    sources = manifest.setdefault("provenance", {}).setdefault("sources", [])
    seen = {source.get("url") for source in sources}
    for library in libraries:
        source = library.pop("source", None)
        if source and source not in seen:
            sources.append({"kind": "historical", "url": source})
            seen.add(source)


def _launch_fields(info: dict) -> dict:
    fields = {}
    arguments = info.get("minecraftArguments")
    if isinstance(arguments, str):
        tweakers = _tweak_classes(arguments)
        fields["tweakers"] = tweakers
        fields["minecraftArguments"] = _strip_tweaks(arguments)
    main_class = info.get("mainClass")
    if isinstance(main_class, str) and main_class:
        fields["mainClass"] = main_class
    jvm_arguments = info.get("jvmArguments")
    if isinstance(jvm_arguments, list):
        fields["jvmArguments"] = jvm_arguments
    for key, target in (
        ("minimumLauncherVersion", "minimumLauncherVersion"),
        ("inheritsFrom", "inheritsFrom"),
        ("assets", "assets"),
    ):
        if info.get(key) is not None:
            fields[target] = info[key]
    return fields


def _forge_library(artifact: Artifact, *, role: str) -> dict:
    library = artifact.as_dict()
    library["role"] = role
    return library


def _installer(artifact: Artifact) -> dict:
    installer = artifact.as_dict()
    installer["profile"] = "install_profile.json"
    installer["executable"] = False
    return installer


def _jar_mod(artifact: Artifact, contains_meta_inf: bool) -> dict:
    item = artifact.as_dict()
    item["order"] = 0
    item["install"] = {
        "metaInf": "exclude" if contains_meta_inf else "preserve",
        "duplicates": "replace",
    }
    return item


def _checksum(checksums) -> str | None:
    if not isinstance(checksums, list):
        return None
    for value in checksums:
        if isinstance(value, str) and SHA1.match(value.lower()):
            return value.lower()
    return None


def _https(url: str) -> str:
    if url.startswith("http://"):
        return "https://" + url[len("http://") :]
    return url


def _profile_time(info: dict) -> str:
    for key in ("time", "releaseTime"):
        value = info.get(key)
        if not isinstance(value, str):
            continue
        normalised = normalise_time(value)
        if normalised and not normalised.startswith("1960-"):
            return normalised
    raise IncompleteMetadata("install profile has no verifiable release time")


def _zip_time(value: datetime.datetime | None, version: str) -> str:
    if value is None:
        raise IncompleteMetadata(f"{version}: artifact ZIP has no timestamps")
    return value.isoformat()


def normalise_time(value: str) -> str | None:
    value = value.strip()
    if value.endswith("Z"):
        value = value[:-1] + "+00:00"
    value = TZ_SUFFIX.sub(r"\1:\2", value)
    try:
        parsed = datetime.datetime.fromisoformat(value)
    except ValueError:
        return None
    if parsed.tzinfo is None:
        parsed = parsed.replace(tzinfo=datetime.timezone.utc)
    return parsed.isoformat()


def _tweak_classes(arguments: str) -> list[str]:
    tokens = arguments.split()
    return [tokens[index + 1] for index, token in enumerate(tokens[:-1]) if token == "--tweakClass"]


def _strip_tweaks(arguments: str) -> str:
    tokens = arguments.split()
    kept = []
    index = 0
    while index < len(tokens):
        if tokens[index] == "--tweakClass":
            index += 2
            continue
        kept.append(tokens[index])
        index += 1
    return " ".join(kept)
