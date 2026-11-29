# AGENTS.md

Repository guidance for AI coding agents working in this fork of **AUTISM Client**.

## Project Stack & Build Rules

- **Language / Toolchain**: Java 25 (class-file v69), Gradle (`org.gradle.daemon=false` in `gradle.properties`), Fabric Loom `1.17.11`.
- **Mappings**: Official Mojang mappings (`libs.versions.toml` / `build.gradle.kts`). Do **not** introduce Yarn mappings.
- **Variants**: `AUTISM Client` (full) is the primary source of truth; `Autism Lite` is produced from the full JAR via `litePatchVariant` and `liteShrinkJar` in `build.gradle.kts`.

## Verification Commands

- Full build + unit tests + resource verification:
  ```bash
  ./gradlew build test verifyShippedResources
  ```
- Lite variant build & verification (when touching `AutismLiteVariant` or variant-gated modules):
  ```bash
  ./gradlew liteJar verifyLiteJar
  ```

## Critical Boundaries

- **Do not manually edit generated resources**: `build.gradle.kts` generates assets and metadata into `build/generated/resources/autism/main` via `generateVanillaUiAssets`, `generateAutismInspectorMappings`, and `generateAutismPacketSchemas`. Fix the generator logic or source inputs instead.
- **Addon templates**: Keep `addon-templates/` version-synced via `./gradlew syncAddonTemplateVersions` when bumping versions.
- **Decompiled code hygiene**:
  - `.decompile/state.json` and `.decompile/class-hashes.json` track the last synced upstream JAR from `https://autismclient.com/`.
  - Preserve existing comments, docstrings, and formatting in files that did not meaningfully change.
  - If you are fixing a `decompile/*` Pull Request, follow `.agents/skills/decompile-sync/SKILL.md`.
