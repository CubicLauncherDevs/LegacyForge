import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "generator"))

from legacyforge.forge import artifact_url, in_scope, library_base, parse_version
from legacyforge.maven import parse_coordinate
from legacyforge.minecraft import compare_versions


class ForgeVersionTests(unittest.TestCase):
    def test_simple_version(self):
        version = parse_version("1.4.7-6.6.2.534")
        self.assertEqual(version.minecraft, "1.4.7")
        self.assertEqual(version.release, "6.6.2.534")
        self.assertIsNone(version.branch)

    def test_minecraft_suffix(self):
        version = parse_version("1.7.10-10.13.4.1614-1.7.10")
        self.assertEqual(version.minecraft, "1.7.10")
        self.assertEqual(version.release, "10.13.4.1614")
        self.assertIsNone(version.branch)

    def test_branch_suffix(self):
        version = parse_version("1.7.2-10.12.2.1161-mc172")
        self.assertEqual(version.minecraft, "1.7.2")
        self.assertEqual(version.release, "10.12.2.1161")
        self.assertEqual(version.branch, "mc172")

    def test_minecraft_alias(self):
        version = parse_version("1.4.0-5.0.0.326")
        self.assertEqual(version.minecraft, "1.4")

    def test_artifact_url(self):
        version = parse_version("1.6.4-9.11.1.965")
        self.assertEqual(
            artifact_url(version, "installer", "jar"),
            "https://maven.minecraftforge.net/net/minecraftforge/forge/1.6.4-9.11.1.965/forge-1.6.4-9.11.1.965-installer.jar",
        )

    def test_artifact_url_honours_configured_root(self):
        version = parse_version("1.6.4-9.11.1.965")
        self.assertEqual(
            artifact_url(version, "universal", "zip", "https://mirror.example/"),
            "https://mirror.example/net/minecraftforge/forge/1.6.4-9.11.1.965/forge-1.6.4-9.11.1.965-universal.zip",
        )

    def test_library_base_honours_configured_roots(self):
        self.assertEqual(
            library_base("com.google.guava", maven_root="https://m/", libraries_root="https://l/"),
            "https://m/",
        )
        self.assertEqual(
            library_base("net.minecraft", maven_root="https://m/", libraries_root="https://l/"),
            "https://l/",
        )


class ScopeTests(unittest.TestCase):
    def test_legacy_versions_are_in_scope(self):
        for minecraft in ("1.1", "1.2.5", "1.3.1", "1.4", "1.5.2", "1.6.4", "1.7.10"):
            self.assertTrue(in_scope(minecraft), minecraft)

    def test_modern_and_preview_versions_are_out_of_scope(self):
        for minecraft in ("1.8", "1.8.9", "1.9", "1.7.10-pre4", "1.7.10_pre4"):
            self.assertFalse(in_scope(minecraft), minecraft)


class MavenTests(unittest.TestCase):
    def test_coordinate(self):
        coordinate = parse_coordinate("org.scala-lang:scala-library:2.10.2")
        self.assertEqual(coordinate.group, "org.scala-lang")
        self.assertEqual(coordinate.relative_path, "org/scala-lang/scala-library/2.10.2/scala-library-2.10.2.jar")

    def test_version_comparison(self):
        self.assertEqual(compare_versions("17.0", "15.0"), 1)
        self.assertEqual(compare_versions("3.1", "3.3.2"), -1)
        self.assertEqual(compare_versions("4.1", "4.1"), 0)


if __name__ == "__main__":
    unittest.main()
