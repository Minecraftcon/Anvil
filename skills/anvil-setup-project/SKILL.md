---
name: anvil-setup-project
description: Initialize, import from Gradle, or configure an Android/Compose/CUi project for Anvil.
---

# Anvil Project Setup Skill

Use this skill when creating a new Anvil Android project or importing an existing Gradle project.

## New Project
1. Run `anvil setup` once globally to auto-detect `aapt2`, `d8`, `javac`, `kotlinc`, `apksigner`, `adb`, and `android.jar` into `~/.config/anvil/config.json`.
2. Scaffold a project:
   - `anvil init MyApp --lang java`
   - `anvil init MyApp --lang kotlin`
   - `anvil init MyApp --lang cui`
3. Build & install: `anvil install MyApp --run`

## Importing an Existing Gradle Project
1. Run `anvil import-gradle <repo_root>` to parse `gradle/libs.versions.toml`, `settings.gradle.kts`, and `app/build.gradle.kts` into `anvil.json`.
2. If the project uses Jetpack Compose, add `kotlin-compose-compiler-plugin-2.0.21.jar` to `kotlin_plugins` in `anvil.json`.
3. If the project uses Room, add `androidx.room:room-compiler:<version>` to `ksp_processors` in `anvil.json`.
4. Build & install: `anvil install <repo_root>/app --run`
