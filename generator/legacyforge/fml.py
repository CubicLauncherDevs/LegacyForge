import json
import threading
from pathlib import Path

from . import net


class FmlError(RuntimeError):
    pass


class FmlCatalogue:
    def __init__(self, document: dict, cache: net.Cache):
        self._libraries = document.get("libraries", {})
        self._minecraft = document.get("minecraft", {})
        self._cache = cache
        self._resolved: dict[str, dict] = {}
        self._lock = threading.Lock()

    @classmethod
    def load(cls, path: Path, cache: net.Cache) -> "FmlCatalogue":
        return cls(json.loads(path.read_text(encoding="utf-8")), cache)

    def libraries_for(self, minecraft: str) -> list[dict]:
        result = []
        for key in self._minecraft.get(minecraft, []):
            result.append(self.resolve(key))
        return result

    def resolve(self, key: str) -> dict:
        with self._lock:
            if key in self._resolved:
                return dict(self._resolved[key])
            entry = self._libraries.get(key)
            if not entry:
                raise FmlError(f"unknown FML library {key}")
            data = self._cache.get(entry["download"])
            actual = net.sha1(data)
            if actual != entry["sha1"]:
                raise FmlError(f"{key}: expected sha1 {entry['sha1']}, got {actual}")
            library = {
                "name": entry["name"],
                "filename": entry.get("filename", entry["name"].split(":")[1] if ":" in entry["name"] else entry["name"]),
                "url": entry["url"],
                "download": entry["download"],
                "sha1": actual,
                "sha256": net.sha256(data),
                "size": len(data),
                "role": "fml",
                "source": entry["source"],
            }
            self._resolved[key] = library
            return dict(library)
