"""Smart pure-Python Maven + Gradle .module resolver for Anvil."""

from __future__ import annotations

import json
import os
import re
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Dict, Iterable, List, Optional, Set, Tuple

from . import log

REPOS = [
    "https://dl.google.com/dl/android/maven2",
    "https://repo1.maven.org/maven2",
]

M2_CACHE = Path.home() / ".anvil" / "m2"
_OPENER = urllib.request.build_opener(urllib.request.ProxyHandler({}))


_QUAL_RANK = {"snapshot": 0, "alpha": 1, "beta": 2, "rc": 3}

MODULE_REPLACEMENTS: Dict[Tuple[str, str], Tuple[str, str]] = {
    ("com.intellij", "annotations"): ("org.jetbrains", "annotations"),
}


def _ver_key(v: str) -> Tuple[Tuple[int, ...], int, Tuple[int, ...]]:
    base, _, qual = v.partition("-")
    base_nums = tuple(int(x) for x in re.findall(r"\d+", base))
    if not qual:
        return (base_nums, 4, ())
    q_lower = qual.lower()
    rank = 0
    for k, r in _QUAL_RANK.items():
        if k in q_lower:
            rank = r
            break
    q_nums = tuple(int(x) for x in re.findall(r"\d+", qual))
    return (base_nums, rank, q_nums)


def _fetch(url: str, dest: Path) -> bool:
    if dest.is_file():
        return True
    dest.parent.mkdir(parents=True, exist_ok=True)
    try:
        with _OPENER.open(url, timeout=20) as resp:
            dest.write_bytes(resp.read())
        return True
    except (urllib.error.URLError, TimeoutError):
        return False


def _artifact_rel(group: str, artifact: str, version: str, ext: str) -> str:
    g_path = group.replace(".", "/")
    return f"{g_path}/{artifact}/{version}/{artifact}-{version}.{ext}"


def _download_from_repos(rel_path: str) -> Optional[Path]:
    dest = M2_CACHE / rel_path
    if dest.is_file():
        return dest
    log.debug(f"fetch {rel_path}")
    for repo in REPOS:
        if _fetch(f"{repo}/{rel_path}", dest):
            return dest
    return None


def _parse_module(
    mod_path: Path,
) -> Optional[Tuple[Optional[str], List[Tuple[str, str, str]], Dict[Tuple[str, str], str]]]:
    try:
        data = json.loads(mod_path.read_text(encoding="utf-8"))
    except (OSError, json.JSONDecodeError):
        return None

    variants = data.get("variants", [])
    preferred = (
        "androidRuntimeElements-published",
        "androidApiElements-published",
        "jvmRuntimeElements-published",
        "runtimeElements",
        "apiElements",
    )
    chosen = None
    for pname in preferred:
        for v in variants:
            if v.get("name") == pname:
                chosen = v
                break
        if chosen:
            break
    if not chosen:
        return None

    constraints: Dict[Tuple[str, str], str] = {}
    for c in chosen.get("dependencyConstraints", []):
        cg = c.get("group", "")
        ca = c.get("module", "")
        cver_obj = c.get("version", {})
        cver = cver_obj.get("requires", "") if isinstance(cver_obj, dict) else ""
        if cg and ca and cver and not cver.startswith("["):
            constraints[(cg, ca)] = cver

    deps: List[Tuple[str, str, str]] = []
    avail = chosen.get("available-at")
    if isinstance(avail, dict):
        g = avail.get("group", "")
        a = avail.get("module", "")
        ver = avail.get("version", "")
        if g and a and ver:
            deps.append((g, a, ver))
        return None, deps, constraints

    excluded: Set[Tuple[str, str]] = set()
    for d in chosen.get("dependencies", []):
        g = d.get("group", "")
        a = d.get("module", "")
        ver_obj = d.get("version", {})
        ver = ""
        if isinstance(ver_obj, dict):
            ver = ver_obj.get("strictly") or ver_obj.get("requires", "")
        for ex in d.get("excludes", []):
            eg, ea = ex.get("group", "*"), ex.get("module", "*")
            if eg != "*" and ea != "*":
                excluded.add((eg, ea))
        if g and a and ver and not ver.startswith("["):
            deps.append((g, a, ver))
    deps = [(g, a, v) for (g, a, v) in deps if (g, a) not in excluded]

    files = chosen.get("files", [])
    ext: Optional[str] = None
    if files:
        fname = files[0].get("name", "")
        if fname.endswith(".aar"):
            ext = "aar"
        elif fname.endswith(".jar"):
            ext = "jar"
    return ext, deps, constraints


def _parse_pom(
    pom_path: Path,
) -> Tuple[str, List[Tuple[str, str, str]], Dict[Tuple[str, str], str]]:
    tree = ET.parse(pom_path)
    root = tree.getroot()
    ns = ""
    if root.tag.startswith("{"):
        ns = root.tag.split("}")[0] + "}"

    pkg_el = root.find(f"{ns}packaging")
    packaging = pkg_el.text.strip() if pkg_el is not None and pkg_el.text else "jar"

    constraints: Dict[Tuple[str, str], str] = {}
    dm_el = root.find(f"{ns}dependencyManagement/{ns}dependencies")
    if dm_el is not None:
        for dep in dm_el.findall(f"{ns}dependency"):
            g = dep.findtext(f"{ns}groupId", "").strip()
            a = dep.findtext(f"{ns}artifactId", "").strip()
            v = dep.findtext(f"{ns}version", "").strip()
            if g and a and v and not v.startswith("[") and not v.startswith("$"):
                constraints[(g, a)] = v

    deps: List[Tuple[str, str, str]] = []
    deps_el = root.find(f"{ns}dependencies")
    if deps_el is not None:
        for dep in deps_el.findall(f"{ns}dependency"):
            scope_el = dep.find(f"{ns}scope")
            scope = scope_el.text.strip() if scope_el is not None and scope_el.text else "compile"
            if scope not in ("compile", "runtime"):
                continue
            opt_el = dep.find(f"{ns}optional")
            if opt_el is not None and opt_el.text and opt_el.text.strip().lower() == "true":
                continue
            g = dep.findtext(f"{ns}groupId", "").strip()
            a = dep.findtext(f"{ns}artifactId", "").strip()
            v = dep.findtext(f"{ns}version", "").strip()
            if g and a and v and not v.startswith("[") and not v.startswith("$"):
                deps.append((g, a, v))
    return packaging, deps, constraints


def resolve_dependencies(coords: Iterable[str]) -> Tuple[List[Path], List[Path]]:
    """Resolve Maven coordinates with highest-version-wins, .module & BOM support."""
    best_versions: Dict[Tuple[str, str], str] = {}
    constraints: Dict[Tuple[str, str], str] = {}
    pkg_types: Dict[Tuple[str, str], Optional[str]] = {}
    explored: Set[Tuple[str, str, str]] = set()
    queue: List[Tuple[str, str, str]] = []
    versionless: List[Tuple[str, str]] = []

    for c in coords:
        parts = c.split(":")
        if len(parts) == 2:
            versionless.append((parts[0], parts[1]))
            continue
        if len(parts) != 3:
            raise ValueError(f"Invalid Maven coordinate (expected g:a:v or g:a): {c}")
        g, a, v = parts
        best_versions[(g, a)] = v
        queue.append((g, a, v))

    def _drain() -> None:
        while queue:
            g, a, v = queue.pop(0)
            if (g, a, v) in explored:
                continue
            if _ver_key(v) < _ver_key(best_versions.get((g, a), "")):
                continue
            explored.add((g, a, v))

            mod_rel = _artifact_rel(g, a, v, "module")
            mod_cache = M2_CACHE / mod_rel
            nomod_cache = M2_CACHE / f"{mod_rel}.nomodule"
            if mod_cache.is_file():
                mod_path: Optional[Path] = mod_cache
            elif nomod_cache.is_file():
                mod_path = None
            else:
                mod_path = _download_from_repos(mod_rel)
                if mod_path is None:
                    nomod_cache.parent.mkdir(parents=True, exist_ok=True)
                    nomod_cache.write_text("", encoding="utf-8")
            mod_info = _parse_module(mod_path) if mod_path else None
            if mod_info is not None:
                ext, sub_deps, mod_constraints = mod_info
                pkg_types[(g, a)] = ext
                for (cg, ca), cv in mod_constraints.items():
                    cur_c = constraints.get((cg, ca))
                    if cur_c is None or _ver_key(cv) > _ver_key(cur_c):
                        constraints[(cg, ca)] = cv
            else:
                pom_path = _download_from_repos(_artifact_rel(g, a, v, "pom"))
                if not pom_path:
                    log.warn(f"could not fetch POM for {g}:{a}:{v}")
                    continue
                packaging, sub_deps, pom_constraints = _parse_pom(pom_path)
                pkg_types[(g, a)] = packaging if packaging in ("aar", "jar") else None
                for (cg, ca), cv in pom_constraints.items():
                    cur_c = constraints.get((cg, ca))
                    if cur_c is None or _ver_key(cv) > _ver_key(cur_c):
                        constraints[(cg, ca)] = cv

            for sg, sa, sv in sub_deps:
                cur = best_versions.get((sg, sa))
                if cur is None or _ver_key(sv) > _ver_key(cur):
                    best_versions[(sg, sa)] = sv
                    queue.append((sg, sa, sv))

    _drain()
    # Apply BOM constraints to both versionless deps and already-discovered transitive deps
    for vg, va in versionless:
        bv = constraints.get((vg, va))
        if bv:
            cur = best_versions.get((vg, va))
            if cur is None or _ver_key(bv) > _ver_key(cur):
                best_versions[(vg, va)] = bv
                queue.append((vg, va, bv))
        else:
            log.warn(f"no BOM version found for {vg}:{va}")
    for (cg, ca), cv in constraints.items():
        if (cg, ca) in best_versions and _ver_key(cv) > _ver_key(best_versions[(cg, ca)]):
            best_versions[(cg, ca)] = cv
            queue.append((cg, ca, cv))
    _drain()

    for old_ga, new_ga in MODULE_REPLACEMENTS.items():
        if new_ga in best_versions:
            best_versions.pop(old_ga, None)

    jobs = int(os.environ.get("ANVIL_JOBS") or (os.cpu_count() or 4))
    to_fetch = [
        (_artifact_rel(g, a, v, ext), ext)
        for (g, a), v in best_versions.items()
        for ext in (pkg_types.get((g, a)),)
        if ext in ("aar", "jar")
    ]
    jars: List[Path] = []
    aars: List[Path] = []
    if to_fetch:
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            results = pool.map(lambda item: (_download_from_repos(item[0]), item[1]), to_fetch)
            for art_path, ext in results:
                if art_path:
                    if ext == "aar":
                        aars.append(art_path)
                    else:
                        jars.append(art_path)

    return jars, aars
