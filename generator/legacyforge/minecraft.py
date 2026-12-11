import re

from . import net
from .discovery import Sources
from .maven import parse_coordinate


class MinecraftSource:
    def __init__(self, cache: net.Cache, releases: dict[str, dict], sources: Sources):
        self._cache = cache
        self._releases = releases
        self._sources = sources
        self._documents: dict[str, dict] = {}

    def release_time(self, minecraft: str) -> str | None:
        entry = self._releases.get(minecraft)
        return entry["releaseTime"] if entry else None

    def version_json(self, minecraft: str) -> dict | None:
        entry = self._releases.get(minecraft)
        if not entry:
            return None
        if minecraft not in self._documents:
            self._documents[minecraft] = self._cache.get_json(entry["url"], refresh=True)
        return self._documents[minecraft]

    def java(self, minecraft: str) -> dict | None:
        document = self.version_json(minecraft)
        value = (document or {}).get("javaVersion")
        if not isinstance(value, dict) or "majorVersion" not in value:
            return None
        return {"component": value.get("component"), "majorVersion": value["majorVersion"]}

    def library_names(self, minecraft: str) -> set[str]:
        document = self.version_json(minecraft)
        if not document:
            return set()
        return {library["name"] for library in document.get("libraries", []) if "name" in library}


def should_omit_library(minecraft_libraries: set[str], name: str) -> bool:
    candidate = parse_coordinate(name)
    for existing_name in minecraft_libraries:
        try:
            existing = parse_coordinate(existing_name)
        except ValueError:
            continue
        if (existing.group, existing.name, existing.classifier) != (
            candidate.group,
            candidate.name,
            candidate.classifier,
        ):
            continue
        order = compare_versions(existing.version, candidate.version)
        if order >= 0:
            return True
    return False


def compare_versions(left: str, right: str) -> int:
    left_parts = _parts(left)
    right_parts = _parts(right)
    for a, b in zip(left_parts, right_parts):
        if a != b:
            return 1 if a > b else -1
    if len(left_parts) == len(right_parts):
        return 0
    return 1 if len(left_parts) > len(right_parts) else -1


def _parts(value: str) -> tuple:
    parts = []
    for token in re.split(r"[._\-+]", value):
        if token.isdigit():
            parts.append((0, int(token), ""))
        else:
            parts.append((1, 0, token))
    return tuple(parts)
