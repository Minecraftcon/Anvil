"""KSP (Kotlin Symbol Processing) runner for Anvil."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path
from typing import Iterable, List

from .maven import resolve_dependencies

KSP_COORD = "com.google.devtools.ksp:symbol-processing-cmdline:2.0.21-1.0.28"


def run_ksp(
    kotlinc: str,
    processors: Iterable[str],
    src_dirs: Iterable[Path],
    classpath: str,
    out_dir: Path,
    module_name: str,
    extra_plugins: Iterable[str] = (),
    extra_args: Iterable[str] = (),
) -> Tuple[List[Path], List[Path]]:
    """Run KSP via kotlinc -Xplugin and return (generated_kt, generated_java)."""
    proc_list = list(processors)
    if not proc_list:
        return [], []

    ksp_runtime_jars, _ = resolve_dependencies([KSP_COORD])
    proc_jars, _ = resolve_dependencies(proc_list)
    if not ksp_runtime_jars:
        raise RuntimeError(f"Could not resolve {KSP_COORD}")

    ap_cp = ":".join(str(j) for j in proc_jars)
    if out_dir.exists():
        shutil.rmtree(out_dir)
    kt_out = out_dir / "kotlin"
    java_out = out_dir / "java"
    res_out = out_dir / "resources"
    caches_out = out_dir / "caches"
    for d in (kt_out, java_out, res_out, caches_out):
        d.mkdir(parents=True, exist_ok=True)

    sources = [
        str(p)
        for d in src_dirs
        if d.is_dir()
        for ext in ("*.kt", "*.java")
        for p in d.rglob(ext)
    ]
    if not sources:
        return [], []

    opt = "plugin:com.google.devtools.ksp.symbol-processing:"
    schemas_dir = out_dir.parent.parent.parent / "schemas"
    schema_args = (
        ["-P", f"{opt}apoption=room.schemaLocation={schemas_dir}"]
        if schemas_dir.is_dir()
        else []
    )
    cmd = [
        kotlinc,
        "-J-Xmx4g",
        "-language-version",
        "1.9",
        "-classpath",
        classpath,
        *extra_args,
        *[f"-Xplugin={p}" for p in extra_plugins],
        *[f"-Xplugin={j}" for j in ksp_runtime_jars],
        "-P",
        f"{opt}apclasspath={ap_cp}",
        "-P",
        f"{opt}kspOutputDir={out_dir}",
        "-P",
        f"{opt}kotlinOutputDir={kt_out}",
        "-P",
        f"{opt}javaOutputDir={java_out}",
        "-P",
        f"{opt}resourceOutputDir={res_out}",
        "-P",
        f"{opt}cachesDir={caches_out}",
        "-P",
        f"{opt}classOutputDir={out_dir / 'classes'}",
        "-P",
        f"{opt}projectBaseDir={out_dir.parent}",
        *schema_args,
        "-d",
        str(out_dir / "ksp_classes"),
        *sources,
    ]
    print("[anvil] ksp...")
    res = subprocess.run(cmd, text=True)
    if res.returncode != 0:
        raise RuntimeError(f"KSP failed with exit code {res.returncode}")

    return (
        [p for p in kt_out.rglob("*.kt") if "byRounds" not in p.parts],
        [p for p in java_out.rglob("*.java") if "byRounds" not in p.parts],
    )
