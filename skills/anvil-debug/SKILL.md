---
name: anvil-debug
description: Debug Anvil no-Gradle APK builds, Maven/BOM resolution, KSP Room codegen, aapt2 overlays, and adb crashes.
---

# Anvil Debug Skill

Use this skill when an `anvil build` or `anvil install` fails or the resulting APK crashes on device.

## Quick Diagnostics
1. Run `anvil doctor` to verify `aapt2`, `javac`, `d8`, `apksigner`, `kotlinc`, and `android.jar`.
2. Run `anvil -v build <project>` for verbose Maven/KSP/compiler logs.
3. Check `adb logcat -d -s AndroidRuntime:E | tail -n 30` for runtime crashes.

## Common Fixes
- **Unresolved BOM symbol** (e.g. `LocalOverscrollFactory`, `WindowWidthSizeClass`): Add the versionless `group:artifact` (or explicit version) to `deps` in `anvil.json`.
- **Duplicate class in `d8`**: Add the newer artifact version to `deps` in `anvil.json`, or add the old→new mapping to `MODULE_REPLACEMENTS` in `anvil/maven.py`.
- **`aapt2` conflicting/stale resource**: Remove `build/res_compiled` and rebuild.
- **KSP `FileAlreadyExistsException` / missing `*_Impl`**: Ensure `ksp_processors` is set in `anvil.json` (e.g. `androidx.room:room-compiler:2.6.1`); `anvil/ksp.py` cleans `build/gen/ksp` automatically.
- **JDK 25 `kotlinc` crash**: Run with `JAVA_HOME=/usr/lib/jvm/java-17-openjdk-amd64`.
