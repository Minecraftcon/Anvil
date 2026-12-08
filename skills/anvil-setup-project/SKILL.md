---
name: anvil-setup-project
description: Initialize, import from Gradle, or configure an Android/Compose/CUi project for Anvil.
---

# Anvil Project Setup Skill

Use this skill when creating a new Anvil Android project, importing a Gradle project, or configuring `anvil.json`.

## 1. Global Setup (Once per Machine)
```sh
anvil setup    # Auto-detects aapt2, d8, javac, kotlinc, apksigner, adb, android.jar -> ~/.config/anvil/config.json
anvil doctor   # Verifies all required tools
```
- If `android.jar` is not found locally, Anvil auto-fetches `platform-<compile_sdk>_r*.zip` (API 30–35) into `~/.anvil/platforms/android-<compile_sdk>/android.jar`.

## 2. New Project
```sh
anvil init MyApp --lang java    # or kotlin / cui
anvil build MyApp               # build signed APK
anvil install MyApp --run       # build + adb install -r + launch
```
- Use `-j N` / `--jobs N` (or `"jobs": N` in `anvil.json`) to control parallel `aapt2 compile` and Maven download workers.

## 3. Importing an Existing Gradle Project
```sh
anvil import-gradle <repo_root>
```
This parses `gradle/libs.versions.toml` (including versionless BOM-managed entries), `settings.gradle.kts` (`modules`), and `app/build.gradle.kts` (`applicationId`, `minSdk`, `targetSdk`, `freeCompilerArgs` `-opt-in=...`) into `<repo_root>/app/anvil.json`.

For **Jetpack Compose** projects, add to `anvil.json`:
- `kotlin_plugins`: `["~/.anvil/m2/kotlin-compose-compiler-plugin-2.0.21.jar"]`
For **Room** projects, add to `anvil.json`:
- `ksp_processors`: `["androidx.room:room-compiler:2.6.1"]`

## 4. `anvil.json` Reference
- `app_name`, `package_name`, `version_code`, `version_name`
- `min_sdk`, `target_sdk`, `compile_sdk`, `jobs`, `abis` (`["arm64-v8a"]`)
- `deps`: `["group:artifact:version", "group:artifact"]` (supports `.module`, `.pom`, BOM `dependencyConstraints`, `excludes`, `strictly`)
- `modules`: `["../color"]` (local library modules)
- `jars`, `aars`: local `.jar` / `.aar` paths
- `kotlin_plugins`, `kotlin_args`, `ksp_processors`
- `include_dirs`, `cui_include`, `cui_sources` (for C/C++/CUi native `.so` builds via `clang++`)
- `tools`: per-project overrides for `aapt2`, `javac`, `kotlinc`, `d8`, `apksigner`, `adb`, `clangxx`, `android_jar`
