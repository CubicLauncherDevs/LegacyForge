import hashlib

from . import jsonio
from .forge import COMPONENT_UID, ForgeVersion

COMPONENT_NAME = "Forge"


def manifest_path(version: ForgeVersion) -> str:
    return f"versions/{version.maven_version}.json"


def global_index() -> dict:
    return {
        "formatVersion": 1,
        "components": [
            {
                "uid": COMPONENT_UID,
                "name": COMPONENT_NAME,
                "index": f"{COMPONENT_UID}/index.json",
            }
        ],
    }


def component_index(
    manifests: list[tuple[ForgeVersion, dict]],
    discovered: list[dict],
    promotions: dict[str, dict[str, str]],
) -> dict:
    versions = []
    for version, manifest in sorted(
        manifests, key=lambda item: (item[0].minecraft_key, item[0].order, item[0].maven_version)
    ):
        content = jsonio.dump(manifest).encode("utf-8")
        minecraft = manifest["minecraft"]
        promotion = promotions.get(minecraft, {})
        entry = {
            "version": version.release,
            "mavenVersion": version.maven_version,
            "minecraft": minecraft,
            "releaseTime": manifest["releaseTime"],
            "installMethod": manifest["installMethod"],
            "recommended": promotion.get("recommended") == version.release,
            "latest": promotion.get("latest") == version.release,
            "path": manifest_path(version),
            "sha256": hashlib.sha256(content).hexdigest(),
            "size": len(content),
            "compatibility": manifest.get("compatibility", {}),
        }
        if version.branch:
            entry["branch"] = version.branch
        versions.append(entry)
    return {
        "formatVersion": 1,
        "uid": COMPONENT_UID,
        "name": COMPONENT_NAME,
        "versions": versions,
        "discovered": sorted(
            discovered, key=lambda item: (item["minecraft"], item["mavenVersion"])
        ),
    }
