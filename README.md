# Anvil

A lightweight, no-Gradle, no-full-SDK APK builder in Python 3 for Termux and Linux.

## Install / Update

```sh
curl -fsSL https://raw.githubusercontent.com/Minecraftcon/Anvil/master/install.sh | sh
```

This installs Anvil to `~/.local/share/anvil`, creates the `anvil` wrapper in `~/.local/bin/anvil` (or `$PREFIX/bin/anvil` on Termux), runs `anvil setup`, and installs the `anvil-debug` and `anvil-setup-project` agent skills.

Re-run the same command anytime to update.

## Setup & Diagnostics

```sh
anvil doctor   # Check required tools (aapt2, javac, d8, apksigner, android.jar)
anvil setup    # Auto-detect tools and save ~/.config/anvil/config.json
```

On Termux, install the minimal tools with:
```sh
pkg install python aapt2 openjdk-17 d8 apksigner kotlin clang
```

## Usage

### New Project
```sh
anvil init MyApp --lang java    # or kotlin / cui
anvil build MyApp
anvil install MyApp --run       # build + adb install -r + launch
```

### Import Existing Gradle Project
```sh
anvil import-gradle MyGradleRepo
anvil install MyGradleRepo/app --run
```

## Configuration (`anvil.json`)

- `deps`: Maven coordinates (`group:artifact:version` or versionless `group:artifact` resolved via BOMs)
- `modules`: Local library module paths (e.g. `["../color"]`)
- `kotlin_plugins`: Compiler plugin JARs (e.g. Jetpack Compose compiler plugin)
- `kotlin_args`: Extra `kotlinc` flags (e.g. `["-opt-in=..."]`)
- `ksp_processors`: KSP annotation processors (e.g. `["androidx.room:room-compiler:2.6.1"]`)
- `include_dirs`: C/C++ header directories for `clang++`
- `tools`: Per-project overrides for `aapt2`, `javac`, `kotlinc`, `d8`, `apksigner`, `adb`, `clangxx`, `android_jar`
