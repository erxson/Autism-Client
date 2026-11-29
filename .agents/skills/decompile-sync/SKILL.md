---
name: decompile-sync
description: Fix compilation errors, dependency drift, and Vineflower decompiler artifacts in automated decompile/* PRs for AUTISM Client.
---

# Decompile Sync Skill

Use this workflow when checking out a `decompile/<version>` branch/PR created by `.github/workflows/sync-upstream-jar.yml`.

## 1. Inspect the Upstream Diff & Build Errors

1. Read `.decompile/state.json` and check `git diff main...HEAD --stat` to see which classes were added, modified, or deleted.
2. Run the build locally to get exact compiler/test diagnostics:
   ```bash
   ./gradlew build test verifyShippedResources
   ```
3. If `fetch_and_check.py` flagged obfuscation (`Obfuscation detected: YES`), **stop and report** to the user before committing mass-renamed classes.

## 2. Reconcile Dependencies & Versions

1. Check `gradle/libs.versions.toml` against the new `fabric.mod.json` (in the upstream JAR) for `mod-version`, `minecraft`, `fabric-loader`, and `fabric-api`.
2. Check if new bundled libraries appeared in `META-INF/jars/` of the upstream JAR; if compilation fails due to missing third-party imports, add the corresponding `implementation(...)` + `include(...)` entries in `build.gradle.kts`.
3. If `mod-version` or `minecraft` changed, run `./gradlew syncAddonTemplateVersions` if needed.

## 3. Fix Common Vineflower Artifacts

- **Mixins (`autismclient/mixin/**`)**:
  - Restore `@Shadow`, `@Final`, `@Mutable`, `@Inject`, `@Redirect`, `@WrapOperation` (MixinExtras) annotations or method signatures if Vineflower altered parameter names/types or exposed synthetic `CallbackInfo` / `Operation` calls awkwardly.
  - Do not leave decompiled `handler$...` or `mixin$...` synthetic bridge methods if the original `@Inject`/`@WrapOperation` already targets the method.
- **Java 25 Lambdas, Generics, and Records**:
  - Add explicit type arguments or casts where Vineflower emitted ambiguous lambdas or raw `Object` returns.
  - Collapse synthetic `access$...` or `lambda$...` helper methods back into clean lambdas or method references when they cause visibility or signature errors.
- **Switch Expressions & Pattern Matching**:
  - Fix decompiled `switch` fallthroughs or missing `default` branches that `javac` rejects as non-exhaustive.
- **Resource & Generated Files**:
  - Never hand-edit `build/generated/resources/autism/main`. If `verifyShippedResources` fails, update the generator tables in `build.gradle.kts` or `src/main/resources/`.

## 4. Minimize Diff Noise & Verify

1. If a file was only reformatted without functional bytecode changes, revert the noisy formatting diff.
2. Re-run until completely green:
   ```bash
   ./gradlew build test verifyShippedResources
   ```
3. If `AutismLiteVariant` or variant-gated classes changed, also verify:
   ```bash
   ./gradlew liteJar verifyLiteJar
   ```
4. Update the PR description with a short summary of fixed decompiler issues and mark the PR Ready for review.
