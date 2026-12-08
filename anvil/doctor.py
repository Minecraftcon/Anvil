"""Environment and toolchain diagnostics for Anvil."""

from __future__ import annotations

from pathlib import Path
from typing import List, Tuple

from .config import AnvilConfig

TOOL_CHECKS: List[Tuple[str, str, str]] = [
    ("aapt2", "Required", "pkg install aapt2"),
    ("javac", "Required", "pkg install openjdk-17"),
    ("d8", "Recommended (or dx)", "pkg install d8"),
    ("dx", "Fallback for d8", "pkg install dx"),
    ("apksigner", "Required", "pkg install apksigner"),
    ("keytool", "Required for debug keystore", "pkg install openjdk-17"),
    ("kotlinc", "Optional (Kotlin)", "pkg install kotlin"),
    ("clangxx", "Optional (CUi / C++ NDK)", "pkg install clang"),
]


def run_doctor(project_dir: Path) -> int:
    cfg = AnvilConfig.load(project_dir)
    print("Anvil Toolchain Doctor")
    print("=" * 40)

    missing_required = 0
    for name, role, hint in TOOL_CHECKS:
        resolved = cfg.resolve_tool(name)
        status = resolved if resolved else f"MISSING ({hint})"
        print(f"  {name:<10} [{role:<26}] -> {status}")
        if not resolved and role.startswith("Required"):
            missing_required += 1

    android_jar = cfg.resolve_android_jar()
    jar_status = android_jar if android_jar else "MISSING (set tools.android_jar or ANDROID_JAR)"
    print(f"  {'android.jar':<10} [{'Required':<26}] -> {jar_status}")
    if not android_jar:
        missing_required += 1

    print("=" * 40)
    if missing_required == 0:
        print("All required tools are ready.")
        return 0
    print(f"{missing_required} required item(s) missing.")
    return 1
