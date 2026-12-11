import json
import sys
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "generator"))

from legacyforge.artifacts import Artifact
from legacyforge.forge import parse_version
from legacyforge.minecraft import should_omit_library
from legacyforge.normalize import _jar_mod, _launch_fields, normalise_time

FIXTURES = Path(__file__).resolve().parent / "fixtures"


class LaunchProfileTests(unittest.TestCase):
    def test_1_5_2_installer_profile(self):
        profile = json.loads((FIXTURES / "install_profile_1.5.2-7.8.0.700.json").read_text())
        fields = _launch_fields(profile["versionInfo"])
        self.assertEqual(fields["mainClass"], "net.minecraft.launchwrapper.Launch")
        self.assertEqual(fields["tweakers"], ["net.minecraftforge.legacy._1_5_2.LibraryFixerTweaker"])
        self.assertNotIn("--tweakClass", fields["minecraftArguments"])

    def test_1_7_10_installer_profile(self):
        profile = json.loads((FIXTURES / "install_profile_1.7.10-10.13.4.1614-1.7.10.json").read_text())
        fields = _launch_fields(profile["versionInfo"])
        self.assertEqual(fields["mainClass"], "net.minecraft.launchwrapper.Launch")
        self.assertEqual(fields["tweakers"], ["cpw.mods.fml.common.launcher.FMLTweaker"])
        self.assertEqual(fields["minimumLauncherVersion"], 14)
        self.assertEqual(fields["assets"], "1.7.10")


class DependencyTests(unittest.TestCase):
    def test_minecraft_provided_libraries_are_omitted(self):
        minecraft = {"com.google.guava:guava:17.0", "org.ow2.asm:asm-all:4.1"}
        self.assertTrue(should_omit_library(minecraft, "com.google.guava:guava:17.0"))
        self.assertTrue(should_omit_library(minecraft, "com.google.guava:guava:15.0"))
        self.assertTrue(should_omit_library(minecraft, "org.ow2.asm:asm-all:4.0"))


class TimeTests(unittest.TestCase):
    def test_offset_normalisation(self):
        self.assertEqual(normalise_time("2015-12-10T00:05:37-0500"), "2015-12-10T00:05:37-05:00")
        self.assertEqual(normalise_time("2013-07-01T23:03:02-0700"), "2013-07-01T23:03:02-07:00")

    def test_invalid_time(self):
        self.assertIsNone(normalise_time("not-a-time"))


class JarModTests(unittest.TestCase):
    def test_install_rules(self):
        artifact = Artifact(parse_version("1.4.7-6.6.2.534"), "universal", "zip", "a" * 40, 123)
        item = _jar_mod(artifact, True)
        self.assertEqual(item["install"], {"metaInf": "exclude", "duplicates": "replace"})
        self.assertEqual(item["order"], 0)
        self.assertEqual(item["sha1"], "a" * 40)


if __name__ == "__main__":
    unittest.main()
