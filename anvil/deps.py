"""AAR dependency unpacking for Anvil."""

from __future__ import annotations

import shutil
import xml.etree.ElementTree as ET
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Iterable, List, Tuple

from .cache import BuildCache, compute_signature


@dataclass
class UnpackedDeps:
    jars: List[Path] = field(default_factory=list)
    res_dirs: List[Path] = field(default_factory=list)
    native_libs: List[Tuple[str, Path]] = field(default_factory=list)
    packages: List[str] = field(default_factory=list)
    manifests: List[Path] = field(default_factory=list)


def unpack_aars(
    aar_paths: Iterable[Path],
    build_dir: Path,
    cache: BuildCache,
    abis: Iterable[str],
) -> UnpackedDeps:
    deps = UnpackedDeps()
    aars_root = build_dir / "aars"
    allowed_abis = set(abis)

    for aar in aar_paths:
        if not aar.is_file():
            raise FileNotFoundError(f"AAR not found: {aar}")
        out_dir = aars_root / aar.stem
        sig = compute_signature([aar])
        marker = out_dir / ".unpacked"

        if cache.is_dirty(f"aar:{aar}", sig, [marker]):
            if out_dir.exists():
                shutil.rmtree(out_dir)
            out_dir.mkdir(parents=True, exist_ok=True)
            with zipfile.ZipFile(aar, "r") as zf:
                zf.extractall(out_dir)
            marker.write_text(sig, encoding="utf-8")
            cache.mark_clean(f"aar:{aar}", sig)

        classes_jar = out_dir / "classes.jar"
        if classes_jar.is_file():
            deps.jars.append(classes_jar)

        res_dir = out_dir / "res"
        if res_dir.is_dir():
            deps.res_dirs.append(res_dir)
        aar_manifest = out_dir / "AndroidManifest.xml"
        if aar_manifest.is_file():
            deps.manifests.append(aar_manifest)
            try:
                pkg = ET.parse(aar_manifest).getroot().attrib.get("package", "")
                if pkg and pkg not in deps.packages and res_dir.is_dir():
                    deps.packages.append(pkg)
            except ET.ParseError:
                pass

        jni_dir = out_dir / "jni"
        if jni_dir.is_dir():
            for abi_dir in jni_dir.iterdir():
                if abi_dir.is_dir() and abi_dir.name in allowed_abis:
                    for so in abi_dir.glob("*.so"):
                        deps.native_libs.append((abi_dir.name, so))

    return deps
