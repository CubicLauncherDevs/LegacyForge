import re
from dataclasses import dataclass

MAVEN_ROOT = "https://maven.minecraftforge.net"
LIBRARIES_ROOT = "https://libraries.minecraft.net"
FORGE_GROUP = "net.minecraftforge"
FORGE_ARTIFACT = "forge"
COMPONENT_UID = "net.minecraftforge"

_VERSION = re.compile(r"^(?P<mc>\d+(?:\.\d+)+)-(?P<forge>\d+(?:\.\d+)+)(?:-(?P<tail>.+))?$")
_NUMERIC = re.compile(r"^\d+(?:\.\d+)+$")

MINECRAFT_ALIASES = {"1.4.0": "1.4"}


@dataclass(frozen=True)
class ForgeVersion:
    maven_version: str
    minecraft: str
    release: str
    branch: str | None = None

    @property
    def is_preview(self) -> bool:
        return self.minecraft.endswith("-pre")

    @property
    def order(self) -> tuple:
        return tuple(int(part) for part in self.release.split("."))

    @property
    def minecraft_key(self) -> tuple:
        return tuple(int(part) for part in self.minecraft.split("."))


def parse_version(maven_version: str) -> ForgeVersion:
    match = _VERSION.match(maven_version)
    if not match:
        raise ValueError(f"unrecognised Forge version: {maven_version}")
    minecraft = MINECRAFT_ALIASES.get(match.group("mc"), match.group("mc"))
    tail = match.group("tail")
    branch = None
    if tail and tail != match.group("mc") and not _NUMERIC.match(tail):
        branch = tail
    return ForgeVersion(maven_version, minecraft, match.group("forge"), branch)


def in_scope(minecraft: str) -> bool:
    try:
        return _version_tuple(minecraft) < (1, 8)
    except ValueError:
        return False


def _version_tuple(value: str) -> tuple:
    if not value or not all(part.isdigit() for part in value.split(".")):
        raise ValueError(value)
    return tuple(int(part) for part in value.split("."))


def maven_dir(version: ForgeVersion, root: str = MAVEN_ROOT) -> str:
    return f"{_root(root)}/{FORGE_GROUP.replace('.', '/')}/{FORGE_ARTIFACT}/{version.maven_version}"


def artifact_filename(version: ForgeVersion, classifier: str, extension: str) -> str:
    name = f"{FORGE_ARTIFACT}-{version.maven_version}"
    if classifier:
        name = f"{name}-{classifier}"
    return f"{name}.{extension}"


def artifact_url(
    version: ForgeVersion, classifier: str, extension: str, root: str = MAVEN_ROOT
) -> str:
    return f"{maven_dir(version, root)}/{artifact_filename(version, classifier, extension)}"


def library_base(
    group: str, *, maven_root: str = MAVEN_ROOT, libraries_root: str = LIBRARIES_ROOT
) -> str:
    if group in ("net.minecraft", "net.java", "org.lwjgl.lwjgl", "net.sf.jopt-simple", "com.paulscode", "lzma"):
        return _slash(libraries_root)
    return _slash(maven_root)


def _root(value: str) -> str:
    return value.rstrip("/")


def _slash(value: str) -> str:
    return f"{_root(value)}/"

