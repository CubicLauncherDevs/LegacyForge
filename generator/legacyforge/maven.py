"""Maven coordinate helpers."""

from dataclasses import dataclass


@dataclass(frozen=True)
class Artifact:
    group: str
    name: str
    version: str
    classifier: str = ""
    extension: str = "jar"

    @property
    def coordinate(self) -> str:
        parts = [f"{self.group}:{self.name}:{self.version}"]
        if self.classifier:
            parts.append(self.classifier)
        if self.extension != "jar":
            parts.append(self.extension)
        return ":".join(parts)

    @property
    def filename(self) -> str:
        suffix = f"-{self.classifier}" if self.classifier else ""
        return f"{self.name}-{self.version}{suffix}.{self.extension}"

    @property
    def relative_path(self) -> str:
        group_path = self.group.replace(".", "/")
        return f"{group_path}/{self.name}/{self.version}/{self.filename}"


def parse_coordinate(text: str) -> Artifact:
    parts = text.split(":")
    if len(parts) not in (3, 4, 5):
        raise ValueError(f"invalid coordinate: {text}")
    group, name, version = parts[:3]
    classifier = parts[3] if len(parts) >= 4 else ""
    extension = parts[4] if len(parts) == 5 else "jar"
    return Artifact(group, name, version, classifier, extension)

