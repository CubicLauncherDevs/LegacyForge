import json
from dataclasses import dataclass
from pathlib import Path

from . import net
from .forge import MINECRAFT_ALIASES, ForgeVersion, in_scope, parse_version


@dataclass(frozen=True)
class Sources:
    forge_versions: str
    forge_promotions: str
    minecraft_manifest: str
    forge_version_meta: str
    forge_maven: str
    minecraft_libraries: str
    fml_mirror: str

    @classmethod
    def load(cls, path: Path) -> "Sources":
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls(
            forge_versions=data["forgeVersions"],
            forge_promotions=data["forgePromotions"],
            minecraft_manifest=data["minecraftManifest"],
            forge_version_meta=data.get(
                "forgeVersionMeta",
                "https://files.minecraftforge.net/net/minecraftforge/forge/{version}/meta.json",
            ),
            forge_maven=data.get("forgeMaven", "https://maven.minecraftforge.net/"),
            minecraft_libraries=data.get("minecraftLibraries", "https://libraries.minecraft.net/"),
            fml_mirror=data.get("fmlMirror", "https://files.prismlauncher.org/fmllibs/"),
        )


def discover_forge_versions(cache: net.Cache, sources: Sources) -> list[ForgeVersion]:
    document = cache.get_json(sources.forge_versions, refresh=True)
    versions = {}
    for minecraft, entries in document.items():
        if not in_scope(minecraft):
            continue
        for entry in entries:
            try:
                version = parse_version(entry)
            except ValueError:
                continue
            if in_scope(version.minecraft):
                versions[version.maven_version] = version
    return sorted(versions.values(), key=lambda item: (item.minecraft_key, item.order, item.maven_version))


def discover_promotions(cache: net.Cache, sources: Sources) -> dict[str, dict[str, str]]:
    document = cache.get_json(sources.forge_promotions, refresh=True)
    result: dict[str, dict[str, str]] = {}
    for key, version in document.get("promos", {}).items():
        if key.endswith("-recommended"):
            minecraft = key[:-12]
            result.setdefault(MINECRAFT_ALIASES.get(minecraft, minecraft), {})["recommended"] = version
        elif key.endswith("-latest"):
            minecraft = key[:-7]
            result.setdefault(MINECRAFT_ALIASES.get(minecraft, minecraft), {})["latest"] = version
    return result


def discover_minecraft_releases(cache: net.Cache, sources: Sources) -> dict[str, dict]:
    document = cache.get_json(sources.minecraft_manifest, refresh=True)
    return {entry["id"]: entry for entry in document["versions"]}

