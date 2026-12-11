import sys
import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "generator"))

from legacyforge import generate
from legacyforge.forge import parse_version


class DiagnosticModeTests(unittest.TestCase):
    def _run(self, directory: str, only: list[str], dry_run: bool):
        version = parse_version("1.4.7-6.6.2.534")
        manifest = {
            "mavenVersion": version.maven_version,
            "version": version.release,
            "minecraft": version.minecraft,
            "releaseTime": "2013-07-01T23:03:02+00:00",
            "installMethod": "jar-mod",
            "compatibility": {"metadata": "complete", "launchTested": False},
        }
        sources = SimpleNamespace()
        with mock.patch.object(generate.Sources, "load", return_value=sources), mock.patch.object(
            generate.Overrides, "load"
        ), mock.patch.object(generate.FmlCatalogue, "load"), mock.patch.object(
            generate, "discover_forge_versions", return_value=[version]
        ), mock.patch.object(
            generate, "discover_promotions", return_value={}
        ), mock.patch.object(
            generate, "discover_minecraft_releases", return_value={}
        ), mock.patch.object(
            generate, "MinecraftSource"
        ), mock.patch.object(
            generate, "Normalizer"
        ), mock.patch.object(
            generate, "_process_version", return_value=(manifest, None, None)
        ):
            args = SimpleNamespace(
                root=directory,
                meta="meta",
                cache=".cache",
                jobs=1,
                only=only,
                dry_run=dry_run,
                accept_artifact_changes=False,
                accept_removals=False,
            )
            self.assertEqual(generate.generate(args), 0)

    def test_only_never_writes_a_partial_index(self):
        with tempfile.TemporaryDirectory() as directory:
            self._run(directory, ["1.4.7-6.6.2.534"], dry_run=False)
            meta = Path(directory) / "meta"
            self.assertFalse((meta / "index.json").exists())
            self.assertFalse((meta / "net.minecraftforge" / "index.json").exists())
            self.assertFalse((meta / "net.minecraftforge" / "versions").exists())

    def test_dry_run_never_writes(self):
        with tempfile.TemporaryDirectory() as directory:
            self._run(directory, [], dry_run=True)
            self.assertFalse((Path(directory) / "meta").exists())


if __name__ == "__main__":
    unittest.main()
