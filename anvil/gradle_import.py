"""Import Gradle libs.versions.toml & build.gradle.kts into anvil.json."""

from __future__ import annotations

import re
from pathlib import Path
from typing import Dict, List

from .config import AnvilConfig

try:
    import tomllib  # Python 3.11+
except ModuleNotFoundError:  # pragma: no cover
    tomllib = None  # type: ignore[assignment]


def _parse_libs_toml(toml_path: Path) -> List[str]:
    if not toml_path.is_file() or tomllib is None:
        return []
    data = tomllib.loads(toml_path.read_text(encoding="utf-8"))
    versions: Dict[str, str] = data.get("versions", {})
    libs: Dict[str, dict] = data.get("libraries", {})
    coords: List[str] = []
    for _, entry in libs.items():
        if not isinstance(entry, dict):
            continue
        mod = entry.get("module")
        if not mod and "group" in entry and "name" in entry:
            mod = f"{entry['group']}:{entry['name']}"
        if not mod:
            continue
        ver = entry.get("version")
        if isinstance(ver, dict):
            ref = ver.get("ref", "")
            ver = versions.get(ref, "")
        if isinstance(ver, str) and ver:
            coords.append(f"{mod}:{ver}")
        else:
            coords.append(mod)
    return coords


def import_gradle_project(root_dir: Path) -> Path:
    """Generate anvil.json in root_dir/app (or root_dir) from Gradle files."""
    app_dir = root_dir / "app" if (root_dir / "app").is_dir() else root_dir
    cfg = AnvilConfig.load(app_dir)
    cfg.app_name = root_dir.name

    gradle_file = app_dir / "build.gradle.kts"
    if gradle_file.is_file():
        text = gradle_file.read_text(encoding="utf-8")
        m = re.search(r'applicationId\s*=\s*"([^"]+)"', text)
        if m:
            cfg.package_name = m.group(1)
        m = re.search(r'minSdk\s*=\s*(\d+)', text)
        if m:
            cfg.min_sdk = int(m.group(1))
        m = re.search(r'targetSdk\s*=\s*(\d+)', text)
        if m:
            cfg.target_sdk = int(m.group(1))
        opt_ins = re.findall(r'"(-opt-in=[^"]+)"', text)
        if opt_ins:
            cfg.kotlin_args = list(dict.fromkeys([*cfg.kotlin_args, *opt_ins]))

    toml_path = root_dir / "gradle" / "libs.versions.toml"
    coords = _parse_libs_toml(toml_path)
    if coords:
        cfg.deps = coords

    settings_file = root_dir / "settings.gradle.kts"
    if settings_file.is_file() and app_dir != root_dir:
        stext = settings_file.read_text(encoding="utf-8")
        mods = re.findall(r'include\(\s*":([^"]+)"\s*\)', stext)
        cfg.modules = [f"../{m}" for m in mods if m != "app"]

    out_cfg = app_dir / "anvil.json"
    cfg.save(out_cfg)
    print(f"[anvil] Imported Gradle config -> {out_cfg} ({len(cfg.deps)} deps, {len(cfg.modules)} modules)")
    return out_cfg
