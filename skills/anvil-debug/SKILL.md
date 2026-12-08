---
name: anvil-debug
description: Debug Anvil no-Gradle APK builds, Maven/BOM resolution, KSP Room codegen, aapt2 overlays, and adb crashes.
---

# Anvil Debug Skill

Use this skill when `anvil build`, `anvil install`, or the resulting APK fails or crashes on device.

## 1. Quick Diagnostics
- `anvil doctor` — Verify `aapt2`, `javac`, `d8`, `apksigner`, `keytool`, `kotlinc`, `clangxx`, and `android.jar`.
- `anvil -v build <project>` — Verbose logging (shows Maven fetches, KSP, `aapt2`, `kotlinc`, `d8`).
- `adb logcat -d -s AndroidRuntime:E | tail -n 30` — Inspect runtime crashes on device.

## 2. Build & Compiler Errors
- **Unresolved BOM symbol** (e.g. `LocalOverscrollFactory`, `WindowWidthSizeClass`): Add the versionless `group:artifact` (e.g. `"androidx.compose.foundation:foundation"`) alongside the BOM in `deps`, or specify an explicit version.
- **Unresolved `BuildConfig` field** (e.g. `FLAVOR`, `DEBUG`, `VERSION_NAME`): `builder.py` generates `BuildConfig.java` in `build/gen/`.
- **Experimental Material / Compose API errors**: Add `"-opt-in=..."` to `kotlin_args` in `anvil.json`.
- **JDK 25 `kotlinc` crash** (`IllegalArgumentException: 25.x`): Run with `JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64`.
- **`kotlinc` / `ksp` OOM (`exit code 137`)**: `kotlinc` uses `-J-Xmx2g` and KSP uses `-J-Xmx4g`.

## 3. `aapt2` & Resource Errors
- **Conflicting / stale `.flat` resources**: Remove `build/res_compiled` and rebuild.
- **Missing `<manifest package="...">`**: `manifest.py` injects `package_name` from `anvil.json` automatically.
- **AAR `R$id` / `R$string` `NoClassDefFoundError` at runtime**: `deps.py` extracts AAR package names and passes `--extra-packages` to `aapt2 link`.

## 4. `d8` & Dexing Errors
- **Single-dex 65K method limit**: `builder.py` passes `--min-api <min_sdk>` to `d8` for automatic multidex (`classes*.dex`).
- **Duplicate class in `d8`**: Add the newer artifact version to `deps` in `anvil.json`, or add the old→new `(group, artifact)` pair to `MODULE_REPLACEMENTS` in `anvil/maven.py`.

## 5. KSP & Room Errors
- **`AppDatabase_Impl does not exist`**: Ensure `"androidx.room:room-compiler:<ver>"` is in `ksp_processors` in `anvil.json`.
- **KSP `FileAlreadyExistsException`**: `ksp.py` cleans `build/gen/ksp` before each run and skips `byRounds/`.

## 6. Runtime Crashes
- **`ProfileInstallerInitializer` `NoClassDefFoundError`**: `manifest.py` strips `androidx.profileinstaller.ProfileInstallerInitializer` from `AndroidManifest.merged.xml`.
- **Cache locations**:
  - Global config: `~/.config/anvil/config.json`
  - Maven cache: `~/.anvil/m2/` (`.nomodule` markers cache 404s)
  - Auto-fetched `android.jar`: `~/.anvil/platforms/android-<compile_sdk>/android.jar`
  - Per-project incremental cache: `<project>/build/.anvil_cache.json`
