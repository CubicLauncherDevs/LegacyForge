# LegacyForge

LegacyForge is an independent metadata repository for legacy Minecraft Forge releases. It discovers, normalizes, validates, and publishes machine-readable metadata for Forge versions targeting Minecraft releases older than 1.8.

The repository does not implement launcher behavior. It does not download Minecraft, install Forge, patch JAR files, or launch the game. Its only responsibility is producing deterministic metadata that any launcher or tool can consume.

## Scope

Supported Minecraft releases:

- 1.1
- 1.2.x
- 1.3.x
- 1.4.x
- 1.5.x
- 1.6.x
- 1.7.x

Minecraft 1.8 and newer releases are intentionally excluded. Pre-release Minecraft versions are excluded. Forge versions are discovered from the official Forge Maven/version listings, so old builds, branch builds, and builds whose target Minecraft release differs from the artifact name are represented when verifiable.

The current generated index contains 1,115 published Forge builds and 6 discovered builds that cannot be published safely:

| Build | Status | Reason |
| --- | --- | --- |
| 1.6.1-8.9.0.749 | incomplete | The universal archive is library-only; no official launch metadata exists |
| 1.6.1-8.9.0.751 | incomplete | The universal archive is library-only; no official launch metadata exists |
| 1.6.4-9.11.1.960 | artifact-missing | No universal or client artifact is available |
| 1.6.4-9.11.1.961 | artifact-missing | No universal or client artifact is available |
| 1.6.4-9.11.1.963 | artifact-missing | No universal or client artifact is available |
| 1.6.4-9.11.1.964 | artifact-missing | No universal or client artifact is available |

These builds remain visible in the component index under `discovered` so consumers can distinguish "not published" from "does not exist upstream".

## Repository layout

```text
LegacyForge/
├── .github/workflows/     Validation, update, and static deployment workflows
├── generator/legacyforge/ Metadata generator and validator (Python, standard library)
├── upstream/              Pinned upstream source locations
├── overrides/             Declarative corrections and historical FML library data
├── schemas/               Versioned JSON schemas
├── meta/                  Generated static metadata
│   ├── index.json
│   └── net.minecraftforge/
│       ├── index.json
│       └── versions/
├── tests/                 Unit tests, repository validation, and real fixtures
├── LICENSE
└── README.md
```

The generated cache is not committed. It lives in `.cache/` and is ignored by Git.

## Metadata model

The global index lists components. The Forge component index lists every published build and every discovered build. Manifests are addressed by their full Maven version so that branch builds and Minecraft-version collisions have stable paths.

```text
meta/index.json
meta/net.minecraftforge/index.json
meta/net.minecraftforge/versions/<mavenVersion>.json
```

Example manifest fields:

- `formatVersion`, `uid`, `name`, `version`, `mavenVersion`, `branch`
- `minecraft`, `releaseTime`, `installMethod`
- `requires`
- `mainClass`, `tweakers`, `minecraftArguments`, `jvmArguments`
- `libraries`, `fmlLibraries`
- `installer`, `jarMods`
- `java`
- `compatibility`
- `provenance`

Install methods:

- `installer`: an upstream installer and `install_profile.json` provide the launch profile and Forge universal library.
- `jar-mod`: the Forge archive is merged into the vanilla client JAR. This covers the pre-installer era and Forge 1.5.2. When an official install profile exists, its launch fields and libraries are still used; the broken main Forge library coordinate is replaced by the actual jar mod.

Jar mods carry explicit application metadata instead of executable instructions:

```json
{
  "name": "net.minecraftforge:forge:1.4.7-6.6.2.534:universal:zip",
  "order": 0,
  "install": {
    "metaInf": "exclude",
    "duplicates": "replace"
  }
}
```

The metadata never contains shell commands, scripts, processors, or executable code.

The component index also records for every published manifest:

- `path`
- `size`
- `sha256` of the manifest itself
- `recommended` and `latest` flags derived from official Forge promotions
- `compatibility.metadata` and `compatibility.launchTested`

`compatibility.launchTested` is `false` unless a build has been verified by an external test. Generating a valid manifest is not treated as proof of effective compatibility.

## Upstream sources

Pinned source locations are recorded in `upstream/sources.json`:

- `https://files.minecraftforge.net/net/minecraftforge/forge/maven-metadata.json`
- `https://files.minecraftforge.net/net/minecraftforge/forge/promotions_slim.json`
- `https://files.minecraftforge.net/net/minecraftforge/forge/<version>/meta.json`
- `https://piston-meta.mojang.com/mc/game/version_manifest_v2.json`
- `https://maven.minecraftforge.net/`
- `https://libraries.minecraft.net/`

Historical FML runtime artifacts are recorded in `overrides/fml/libraries.json`. Most are available from official Maven repositories. A few historical artifacts are only available from the Prism Launcher FML mirror because their original Forge hosts no longer exist. Each entry records its upstream URL, expected SHA-1, and source. The generator downloads and verifies every FML artifact before publishing a manifest that references it.

Provenance entries distinguish:

- `upstream`: data or artifacts taken directly from an upstream source
- `derived`: normalized data computed from an upstream artifact, such as ZIP timestamps
- `historical`: legacy FML artifacts recovered from a historical mirror

No artifact URL, checksum, dependency, or compatibility claim is invented.

## Overrides

Version-specific corrections live in `overrides/*.json`. Each correction requires:

- a unique `id`
- one or more exact Maven versions
- an operation
- a `reason`
- a verifiable `source`

Supported operations include `set`, `remove`, `append`, `addLibraries`, `removeLibraries`, `replaceLibraries`, `addJarMods`, `removeJarMods`, and `setMinecraft`.

The current correction maps Forge builds `4.0.0.172` through `4.0.0.187` to Minecraft 1.3.1. The build `4.0.0.188` changelog states that it is the first build updated to Minecraft 1.3.2, so the earlier builds are corrected from the upstream grouping under 1.3.2.

Overrides are data, not generator exceptions. Adding a new correction should not require editing Python code.

## Generation

Requirements: Python 3.12 or newer. The generator uses only the Python standard library.

```bash
PYTHONPATH=generator python -m legacyforge generate --jobs 8
```

Useful options:

```text
--meta <directory>               Output directory (default: meta)
--cache <directory>              HTTP/ZIP cache (default: .cache)
--jobs <count>                   Concurrent download workers
--only <maven-or-short-version>  Process selected versions for diagnostics
--dry-run                        Build metadata without writing it
--accept-artifact-changes        Allow a registered artifact hash to change
--accept-removals                Allow an existing manifest to be removed
```

The generator:

1. Discovers all in-scope Forge versions.
2. Reads available classifiers for each build.
3. Reads installer profiles directly from remote ZIP central directories with HTTP range requests, without executing installers.
4. Reads legacy ZIP timestamps and META-INF information without downloading whole archives.
5. Normalizes libraries, launch fields, tweakers, Java metadata, and FML dependencies.
6. Applies declarative overrides.
7. Detects changed or removed artifact hashes before writing.
8. Writes only files whose content changed.
9. Validates the complete repository.

Artifact sidecar SHA-1 checksums are refreshed on every update. When no sidecar exists, the artifact is downloaded within a bounded size limit and its SHA-1 and SHA-256 are computed. Downloads and decompressed members are size-limited. Remote ZIP reads enforce CRC checks and reject unsupported or malformed archives.

## Validation

```bash
PYTHONPATH=generator python -m legacyforge validate
```

Validation checks:

- JSON schemas for the global index, component index, and manifests
- deterministic serialization of every JSON file
- index/manifest hashes and sizes
- duplicate component versions
- manifest references and orphan manifests
- Minecraft version scope
- required fields and dependency consistency
- HTTPS-only URLs
- checksum formats
- install-method consistency
- provenance presence
- discovered versions and collisions

Invalid metadata is not published by the deployment workflow.

## Tests

```bash
PYTHONPATH=generator python -m unittest discover -s tests -v
```

Tests cover historical version formats, installer profiles from Forge 1.5.2 and 1.7.10, the early 1.3.1/1.3.2 distinction, overrides, index checksums, schema validation, remote ZIP parsing, artifact hash change detection, and validation of the committed metadata.

## Static distribution

Metadata is distributed as static JSON. No backend or dynamic API is required.

GitHub Raw:

```text
https://raw.githubusercontent.com/CubicLauncherDevs/LegacyForge/main/meta/index.json
https://raw.githubusercontent.com/CubicLauncherDevs/LegacyForge/main/meta/net.minecraftforge/index.json
https://raw.githubusercontent.com/CubicLauncherDevs/LegacyForge/main/meta/net.minecraftforge/versions/<mavenVersion>.json
```

GitHub Pages, when enabled for this repository:

```text
https://cubiclauncherdevs.github.io/LegacyForge/index.json
https://cubiclauncherdevs.github.io/LegacyForge/net.minecraftforge/index.json
https://cubiclauncherdevs.github.io/LegacyForge/net.minecraftforge/versions/<mavenVersion>.json
```

The `pages.yml` workflow deploys only `meta/` from `main`, after validation. All paths are stable and cache-friendly.

## Automation

- `validate.yml` runs on pull requests and pushes to `main`. It validates schemas, references, checksums, determinism, and unit tests.
- `update.yml` runs weekly and on demand. It regenerates metadata, validates it, and opens a pull request only when files changed. Unexpected artifact hash changes or manifest removals fail the job instead of silently publishing new hashes.
- `pages.yml` publishes validated metadata from `main` to GitHub Pages.

## Historical notes and limitations

- Forge 1.5.2 has an official installer, but its install profile references a Forge artifact that is not published. LegacyForge represents it as a jar mod and uses the official profile only for launch fields and libraries.
- Forge builds for Minecraft 1.3 through 1.5.1 use a pre-LaunchWrapper FML relaunch mechanism. No official `mainClass` or tweak class is present in those artifacts, so LegacyForge does not invent one. Those manifests publish jar mods and verified FML libraries only.
- Forge 1.6.1 builds `8.9.0.749` and `8.9.0.751` contain library-style universal archives without an official install profile. They remain unpublished until a verifiable launch profile is found.
- Four Forge 1.6.4 builds have sidecars but no published universal or client artifact. They remain in `discovered`.
- Java metadata is included only when Mojang's version manifest provides it. Older releases without that field omit it rather than guessing.
- Historical FML checksums come from the historical artifacts themselves. Where an official Maven copy differs from the historical FML build (for example `asm-all-4.0`), the verified historical mirror is used.
- Effective in-game compatibility has not been tested for every build. `launchTested` remains `false`.

## Contributing

1. Add or update metadata by changing declarative overrides or the generator, not by hand-editing generated manifests.
2. Every override must include a verifiable source and a clear reason.
3. Run generation and validation.
4. Run the test suite.
5. Open a pull request describing the correction and its evidence.

Do not edit files under `meta/` manually. They are generated artifacts.

## License

LegacyForge is licensed under GPL-3.0; see `LICENSE`. Upstream metadata, artifacts, and historical resources remain subject to their respective licenses and attributions. LegacyForge does not redistribute Minecraft files, Forge binaries, or other proprietary artifacts.
