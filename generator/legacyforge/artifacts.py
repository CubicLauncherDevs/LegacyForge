import json
import re
from dataclasses import dataclass

from . import net
from .forge import ForgeVersion, artifact_url
from .remotezip import RemoteZip

INSTALL_PROFILE = "install_profile.json"
_SHA1 = re.compile(r"^[0-9a-f]{40}$")
_INSTALLER_EXTENSIONS = ("jar",)
_MAIN_CLASSIFIERS = ("universal", "client")


class ArtifactError(RuntimeError):
    pass


@dataclass(frozen=True)
class Artifact:
    version: ForgeVersion
    classifier: str
    extension: str
    sha1: str | None
    size: int | None
    sha256: str | None = None

    @property
    def url(self) -> str:
        return artifact_url(self.version, self.classifier, self.extension)

    @property
    def name(self) -> str:
        suffix = f":{self.classifier}" if self.classifier else ""
        extension = "" if self.extension == "jar" else f":{self.extension}"
        return f"net.minecraftforge:forge:{self.version.maven_version}{suffix}{extension}"

    def as_dict(self) -> dict:
        result = {
            "name": self.name,
            "url": "https://maven.minecraftforge.net/",
            "download": self.url,
            "sha1": self.sha1,
        }
        if self.size is not None:
            result["size"] = self.size
        if self.sha256 is not None:
            result["sha256"] = self.sha256
        return result


class ForgeArtifacts:
    def __init__(self, version: ForgeVersion, cache: net.Cache):
        self.version = version
        self.cache = cache
        self.classifiers = self._load_classifiers()
        self._archives: dict[tuple[str, str], RemoteZip] = {}
        self._sidecars: dict[tuple[str, str], str | None] = {}

    def _load_classifiers(self) -> dict[str, set[str]]:
        url = f"https://files.minecraftforge.net/net/minecraftforge/forge/{self.version.maven_version}/meta.json"
        try:
            document = self.cache.get_json(url, refresh=True)
        except net.DownloadNotFound:
            return {}
        result = {}
        for classifier, extensions in document.get("classifiers", {}).items():
            if isinstance(classifier, str) and isinstance(extensions, dict):
                result[classifier] = set(extensions)
        return result

    def exists(self, classifier: str, extension: str) -> bool:
        return extension in self.classifiers.get(classifier, set())

    def installer(self) -> Artifact | None:
        for extension in _INSTALLER_EXTENSIONS:
            if self.exists("installer", extension):
                return self._artifact("installer", extension)
        return None

    def main_candidate(self) -> Artifact | None:
        for classifier in _MAIN_CLASSIFIERS:
            for extension in ("jar", "zip"):
                if self.exists(classifier, extension):
                    return self._artifact(classifier, extension)
        return None

    def archive(self, artifact: Artifact) -> RemoteZip:
        key = (artifact.classifier, artifact.extension)
        if key not in self._archives:
            self._archives[key] = RemoteZip(artifact.url, self.cache)
        return self._archives[key]

    def install_profile(self) -> dict | None:
        installer = self.installer()
        if installer is None:
            return None
        try:
            archive = self.archive(installer)
        except Exception as error:
            raise ArtifactError(f"{self.version.maven_version}: cannot read installer: {error}") from error
        if INSTALL_PROFILE not in archive.entries:
            return None
        return json.loads(archive.read(INSTALL_PROFILE))

    def _artifact(self, classifier: str, extension: str) -> Artifact:
        key = (classifier, extension)
        if key not in self._sidecars:
            sidecar_url = artifact_url(self.version, classifier, extension) + ".sha1"
            text = self.cache.try_get_text(sidecar_url, refresh=True)
            if text is None:
                self._sidecars[key] = None
            else:
                value = text.strip().split()[0].lower()
                self._sidecars[key] = value if _SHA1.match(value) else None
        artifact = Artifact(self.version, classifier, extension, self._sidecars[key], None)
        if artifact.sha1 is None:
            try:
                data = self.cache.get(artifact.url)
            except net.DownloadError:
                return Artifact(artifact.version, artifact.classifier, artifact.extension, None, self._size(artifact))
            return Artifact(
                artifact.version,
                artifact.classifier,
                artifact.extension,
                net.sha1(data),
                len(data),
                net.sha256(data),
            )
        return Artifact(artifact.version, artifact.classifier, artifact.extension, artifact.sha1, self._size(artifact))

    def _size(self, artifact: Artifact) -> int | None:
        try:
            return self.archive(artifact).total_size
        except Exception:
            try:
                return net.content_length(artifact.url)
            except net.DownloadError:
                return None
