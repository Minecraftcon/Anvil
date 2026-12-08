"""6-stage incremental no-Gradle APK build pipeline for Anvil."""

from __future__ import annotations

import os
import subprocess
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import List, Tuple

from . import log
from .cache import BuildCache, compute_signature
from .config import AnvilConfig
from .deps import unpack_aars
from .ksp import run_ksp
from .manifest import merge_manifests
from .maven import resolve_dependencies
from .packager import package_apk


class BuildError(RuntimeError):
    """Raised when a build stage fails."""


def _run(cmd: List[str], step: str) -> None:
    log.info(step)
    res = subprocess.run(cmd, text=True)
    if res.returncode != 0:
        if "kotlinc" in step or "javac" in step:
            log.hint("if a symbol is unresolved, add its Maven coordinate (e.g. BOM-managed libs) to 'deps' in anvil.json")
        elif "d8" in step:
            log.hint("if d8 reports duplicate classes, add the newer artifact version to 'deps' in anvil.json")
        elif "aapt2" in step:
            log.hint("if aapt2 reports conflicting/stale resources, try removing build/res_compiled")
        raise BuildError(f"{step} failed with exit code {res.returncode}")


def _require_tool(cfg: AnvilConfig, name: str) -> str:
    tool = cfg.resolve_tool(name)
    if not tool:
        raise BuildError(
            f"Required tool '{name}' not found. Run 'anvil doctor' or set it in anvil.json."
        )
    return tool


def build_library_module(
    mod_dir: Path,
    parent_cfg: AnvilConfig,
    android_jar: str,
    parent_jars: List[Path] = (),
) -> Tuple[Path, List[Path], List[Path], List[str]]:
    """Compile a local library module -> (classes_dir, extra_jars, res_dirs, extra_pkgs)."""
    cfg = AnvilConfig.load(mod_dir)
    build_dir = mod_dir / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    cache = BuildCache(build_dir / ".anvil_cache.json")

    maven_jars, maven_aars = resolve_dependencies(cfg.deps) if cfg.deps else ([], [])
    unpacked = unpack_aars(maven_aars, build_dir, cache, parent_cfg.abis)
    mod_jars = [*maven_jars, *unpacked.jars]

    src_dir = mod_dir / "src"
    kt_files = list(src_dir.rglob("*.kt")) if src_dir.is_dir() else []
    java_files = list(src_dir.rglob("*.java")) if src_dir.is_dir() else []

    classes_dir = build_dir / "classes"
    classes_dir.mkdir(exist_ok=True)
    cp = ":".join([android_jar, *[str(j) for j in mod_jars], *[str(j) for j in parent_jars]])
    sig = compute_signature([*kt_files, *java_files, *mod_jars, *parent_jars])
    existing = list(classes_dir.rglob("*.class"))
    if (kt_files or java_files) and cache.is_dirty(
        "lib_compile", sig, existing[:1] if existing else [classes_dir / "__missing__"]
    ):
        if kt_files:
            kotlinc = _require_tool(parent_cfg, "kotlinc")
            plugin_flags = [f"-Xplugin={p}" for p in parent_cfg.kotlin_plugins]
            _run(
                [kotlinc, "-classpath", cp, *plugin_flags, "-d", str(classes_dir), *[str(f) for f in kt_files], *[str(f) for f in java_files]],
                f"kotlinc ({mod_dir.name})",
            )
        if java_files:
            javac = _require_tool(parent_cfg, "javac")
            j_cp = f"{cp}:{classes_dir}" if kt_files else cp
            _run(
                [javac, "-source", "1.8", "-target", "1.8", "-classpath", j_cp, "-d", str(classes_dir), *[str(f) for f in java_files]],
                f"javac ({mod_dir.name})",
            )
        cache.mark_clean("lib_compile", sig)
    cache.save()

    res_dirs: List[Path] = []
    for cand in (mod_dir / "res", mod_dir / "src" / "main" / "res"):
        if cand.is_dir():
            res_dirs.append(cand)
            break
    res_dirs.extend(unpacked.res_dirs)
    return classes_dir, mod_jars, res_dirs, unpacked.packages


def build_project(project_dir: Path, release: bool = False) -> Path:
    cfg = AnvilConfig.load(project_dir)
    build_dir = project_dir / "build"
    build_dir.mkdir(parents=True, exist_ok=True)
    cache = BuildCache(build_dir / ".anvil_cache.json")
    try:
        return _build_project_inner(project_dir, build_dir, cfg, cache, release)
    finally:
        cache.save()


def _build_project_inner(
    project_dir: Path,
    build_dir: Path,
    cfg: AnvilConfig,
    cache: BuildCache,
    release: bool,
) -> Path:

    aapt2 = _require_tool(cfg, "aapt2")
    android_jar = cfg.resolve_android_jar()
    if not android_jar:
        raise BuildError(
            "android.jar not found. Set 'tools.android_jar' in anvil.json or ANDROID_JAR."
        )

    manifest = project_dir / "AndroidManifest.xml"
    if not manifest.is_file():
        manifest = project_dir / "src" / "main" / "AndroidManifest.xml"
    if not manifest.is_file():
        raise BuildError(f"Missing AndroidManifest.xml in {project_dir} or src/main/")

    # 0. Resolve Maven deps, local modules, unpack AARs & collect external JARs
    maven_jars, maven_aars = resolve_dependencies(cfg.deps) if cfg.deps else ([], [])
    aar_paths = [Path(p) if Path(p).is_absolute() else project_dir / p for p in cfg.aars]
    aar_paths.extend(maven_aars)
    unpacked = unpack_aars(aar_paths, build_dir, cache, cfg.abis)
    extra_jars = [Path(p) if Path(p).is_absolute() else project_dir / p for p in cfg.jars]
    extra_jars.extend(maven_jars)
    extra_jars.extend(unpacked.jars)

    module_classes: List[Path] = []
    for mod in cfg.modules:
        mod_dir = Path(mod) if Path(mod).is_absolute() else project_dir / mod
        m_cls, m_jars, m_res, m_pkgs = build_library_module(mod_dir, cfg, android_jar, extra_jars)
        module_classes.append(m_cls)
        extra_jars.extend(m_jars)
        unpacked.res_dirs.extend(m_res)
        for p in m_pkgs:
            if p not in unpacked.packages:
                unpacked.packages.append(p)

    # 1. Resources: incremental aapt2 compile + link
    res_dir = project_dir / "res"
    if not res_dir.is_dir():
        res_dir = project_dir / "src" / "main" / "res"
    compiled_res_dir = build_dir / "res_compiled"
    compiled_res_dir.mkdir(exist_ok=True)
    flat_files: List[Path] = []

    res_roots = [("app", res_dir)] if res_dir.is_dir() else []
    res_roots.extend((r_root.parent.name, r_root) for r_root in unpacked.res_dirs)
    jobs = int(os.environ.get("ANVIL_JOBS") or cfg.jobs or (os.cpu_count() or 4))
    res_tasks: List[Tuple[List[str], str, str, str]] = []
    for scope_name, r_root in res_roots:
        scope_out = compiled_res_dir / scope_name
        scope_out.mkdir(exist_ok=True)
        for res_file in sorted(r_root.rglob("*")):
            if res_file.is_file() and res_file.parent != r_root:
                key = f"res:{scope_name}:{res_file.relative_to(r_root)}"
                sig = compute_signature([res_file])
                if cache.is_dirty(key, sig):
                    res_tasks.append((
                        [aapt2, "compile", str(res_file), "-o", str(scope_out)],
                        f"aapt2 compile {scope_name}/{res_file.name}",
                        key,
                        sig,
                    ))
    if res_tasks:
        with ThreadPoolExecutor(max_workers=jobs) as pool:
            futs = [(pool.submit(_run, cmd, step), key, sig) for cmd, step, key, sig in res_tasks]
            for fut, key, sig in futs:
                fut.result()
                cache.mark_clean(key, sig)
    aar_flats = sorted(
        p for p in compiled_res_dir.rglob("*.flat") if p.parent.name != "app"
    )
    app_flats = sorted((compiled_res_dir / "app").glob("*.flat")) if (compiled_res_dir / "app").is_dir() else []
    flat_files = [*aar_flats, *app_flats]

    gen_dir = build_dir / "gen"
    gen_dir.mkdir(exist_ok=True)

    # Generate BuildConfig.java
    bc_dir = gen_dir / Path(*cfg.package_name.split("."))
    bc_dir.mkdir(parents=True, exist_ok=True)
    bc_file = bc_dir / "BuildConfig.java"
    bc_content = (
        f"package {cfg.package_name};\n\n"
        f"public final class BuildConfig {{\n"
        f"    public static final boolean DEBUG = {'false' if release else 'true'};\n"
        f"    public static final String APPLICATION_ID = \"{cfg.package_name}\";\n"
        f"    public static final String BUILD_TYPE = \"{'release' if release else 'debug'}\";\n"
        f"    public static final String FLAVOR = \"\";\n"
        f"    public static final int VERSION_CODE = {cfg.version_code};\n"
        f"    public static final String VERSION_NAME = \"{cfg.version_name}\";\n"
        f"}}\n"
    )
    if not bc_file.is_file() or bc_file.read_text(encoding="utf-8") != bc_content:
        bc_file.write_text(bc_content, encoding="utf-8")

    resources_ap = build_dir / "resources.ap_"

    link_extra = f"{cfg.min_sdk}:{cfg.target_sdk}:{cfg.version_code}:{cfg.version_name}:{':'.join(unpacked.packages)}"
    link_sig = compute_signature([manifest, *unpacked.manifests, *flat_files], extra=link_extra)
    if cache.is_dirty("aapt2_link", link_sig, [resources_ap]):
        merged_manifest = merge_manifests(
            manifest,
            unpacked.manifests,
            cfg.package_name,
            build_dir / "AndroidManifest.merged.xml",
        )
        extra_pkg_args = (
            ["--extra-packages", ":".join(unpacked.packages)]
            if unpacked.packages
            else []
        )
        overlay_args: List[str] = []
        if flat_files:
            overlay_args.append(str(flat_files[0]))
            for pf in flat_files[1:]:
                overlay_args.extend(["-R", str(pf)])
        link_cmd = [
            aapt2,
            "link",
            "-I",
            android_jar,
            "--manifest",
            str(merged_manifest),
            "--java",
            str(gen_dir),
            "--auto-add-overlay",
            *extra_pkg_args,
            "--min-sdk-version",
            str(cfg.min_sdk),
            "--target-sdk-version",
            str(cfg.target_sdk),
            "--version-code",
            str(cfg.version_code),
            "--version-name",
            cfg.version_name,
            "-o",
            str(resources_ap),
            *overlay_args,
        ]
        _run(link_cmd, "aapt2 link")
        cache.mark_clean("aapt2_link", link_sig)

    # 2. Native / CUi C++ incremental compilation (optional)
    native_libs: List[Tuple[str, Path]] = list(unpacked.native_libs)
    jni_dir = project_dir / "jni"
    cui_srcs = [project_dir / s for s in cfg.cui_sources] if cfg.cui_sources else []
    cpp_files = list(jni_dir.rglob("*.cpp")) if jni_dir.is_dir() else []
    cpp_files.extend([p for p in cui_srcs if p.is_file()])

    if cpp_files:
        clangxx = _require_tool(cfg, "clangxx")
        lib_out_dir = build_dir / "lib"
        obj_out_dir = build_dir / "obj"
        inc_flags: List[str] = []
        for inc in cfg.include_dirs:
            inc_flags.extend(["-I", inc])
        if cfg.cui_include:
            inc_flags.extend(["-I", cfg.cui_include])
        opt_flag = "-O2" if release else "-O0"

        for abi in cfg.abis:
            abi_obj_dir = obj_out_dir / abi
            abi_obj_dir.mkdir(parents=True, exist_ok=True)
            obj_files: List[Path] = []
            for cpp in sorted(cpp_files):
                obj_path = abi_obj_dir / f"{cpp.stem}.o"
                obj_sig = compute_signature([cpp], extra=f"{abi}:{opt_flag}:{inc_flags}")
                if cache.is_dirty(f"obj:{abi}:{cpp}", obj_sig, [obj_path]):
                    _run(
                        [
                            clangxx,
                            "-c",
                            "-fPIC",
                            "-std=c++20",
                            opt_flag,
                            *inc_flags,
                            str(cpp),
                            "-o",
                            str(obj_path),
                        ],
                        f"clang++ ({abi}) {cpp.name}",
                    )
                    cache.mark_clean(f"obj:{abi}:{cpp}", obj_sig)
                obj_files.append(obj_path)

            abi_dir = lib_out_dir / abi
            abi_dir.mkdir(parents=True, exist_ok=True)
            so_path = abi_dir / f"lib{cfg.app_name.lower()}.so"
            so_sig = compute_signature(obj_files, extra=abi)
            if cache.is_dirty(f"so:{abi}", so_sig, [so_path]):
                _run(
                    [
                        clangxx,
                        "-shared",
                        *[str(o) for o in obj_files],
                        "-landroid",
                        "-llog",
                        "-lEGL",
                        "-lGLESv2",
                        "-o",
                        str(so_path),
                    ],
                    f"link {so_path.name} ({abi})",
                )
                cache.mark_clean(f"so:{abi}", so_sig)
            native_libs.append((abi, so_path))

    # 3. Compile Java & Kotlin sources (incremental)
    src_dir = project_dir / "src"
    java_files = list(gen_dir.rglob("*.java"))
    kt_files: List[Path] = []
    if src_dir.is_dir():
        java_files.extend(src_dir.rglob("*.java"))
        kt_files.extend(src_dir.rglob("*.kt"))

    classes_dir = build_dir / "classes"
    classes_dir.mkdir(exist_ok=True)

    jvm_cp = ":".join([android_jar, *[str(m) for m in module_classes], *[str(j) for j in extra_jars]])
    if cfg.ksp_processors:
        kotlinc = _require_tool(cfg, "kotlinc")
        ksp_dir = build_dir / "gen" / "ksp"
        ksp_kt, ksp_java = run_ksp(
            kotlinc,
            cfg.ksp_processors,
            [src_dir, gen_dir],
            jvm_cp,
            ksp_dir,
            cfg.app_name,
            extra_plugins=cfg.kotlin_plugins,
            extra_args=["-opt-in=androidx.compose.material.ExperimentalMaterialApi", *cfg.kotlin_args],
        )
        kt_files.extend(ksp_kt)
        java_files.extend(ksp_java)

    jvm_sig = compute_signature([*java_files, *kt_files, *extra_jars])
    existing_classes = list(classes_dir.rglob("*.class"))
    if cache.is_dirty("jvm_compile", jvm_sig, existing_classes[:1] if existing_classes else [classes_dir / "__missing__"]):
        if kt_files:
            kotlinc = _require_tool(cfg, "kotlinc")
            plugin_flags = [f"-Xplugin={p}" for p in cfg.kotlin_plugins]
            _run(
                [
                    kotlinc,
                    "-J-Xmx2g",
                    "-classpath",
                    jvm_cp,
                    "-opt-in=androidx.compose.material.ExperimentalMaterialApi",
                    *cfg.kotlin_args,
                    *plugin_flags,
                    "-d",
                    str(classes_dir),
                    *[str(f) for f in kt_files],
                    *[str(f) for f in java_files],
                ],
                "kotlinc",
            )
        if java_files:
            javac = _require_tool(cfg, "javac")
            cp = f"{jvm_cp}:{classes_dir}" if kt_files else jvm_cp
            _run(
                [
                    javac,
                    "-source",
                    "1.8",
                    "-target",
                    "1.8",
                    "-classpath",
                    cp,
                    "-d",
                    str(classes_dir),
                    *[str(f) for f in java_files],
                ],
                "javac",
            )
        cache.mark_clean("jvm_compile", jvm_sig)

    # 4. Convert .class -> classes.dex (incremental)
    class_files = sorted(classes_dir.rglob("*.class"))
    for mc in module_classes:
        class_files.extend(sorted(mc.rglob("*.class")))
    if not class_files:
        raise BuildError("No .class files produced.")

    dex_dir = build_dir / "dex"
    dex_dir.mkdir(exist_ok=True)
    dex_sig = compute_signature([*class_files, *extra_jars])
    dex_files = sorted(dex_dir.glob("classes*.dex"))
    if cache.is_dirty("dex", dex_sig, dex_files[:1] if dex_files else [dex_dir / "classes.dex"]):
        d8 = cfg.resolve_tool("d8")
        if d8:
            _run(
                [
                    d8,
                    "--min-api",
                    str(cfg.min_sdk),
                    "--lib",
                    android_jar,
                    "--output",
                    str(dex_dir),
                    *[str(p) for p in class_files],
                    *[str(j) for j in extra_jars],
                ],
                "d8",
            )
        else:
            dx = _require_tool(cfg, "dx")
            _run(
                [dx, "--dex", f"--output={dex_dir / 'classes.dex'}", str(classes_dir)],
                "dx",
            )
        dex_files = sorted(dex_dir.glob("classes*.dex"))
        cache.mark_clean("dex", dex_sig)

    # 5 & 6. Package & Sign APK (incremental)
    assets_dirs = [
        d for d in (project_dir / "assets", project_dir / "src" / "main" / "assets")
        if d.is_dir()
    ]
    asset_files = [f for d in assets_dirs for f in d.rglob("*") if f.is_file()]
    unsigned_apk = build_dir / f"{cfg.app_name}-unsigned.apk"
    final_apk = build_dir / f"{cfg.app_name}.apk"
    pkg_inputs = [resources_ap, *dex_files, *(so for _, so in native_libs), *asset_files]
    pkg_sig = compute_signature(pkg_inputs)

    if cache.is_dirty("package_sign", pkg_sig, [final_apk]):
        log.info("packaging & aligning APK")
        package_apk(unsigned_apk, resources_ap, dex_files, native_libs, assets_dirs)

        keystore = project_dir / cfg.keystore
        if not keystore.is_file():
            keytool = _require_tool(cfg, "keytool")
            _run(
                [
                    keytool,
                    "-genkeypair",
                    "-v",
                    "-keystore",
                    str(keystore),
                    "-storepass",
                    cfg.keystore_pass,
                    "-alias",
                    cfg.key_alias,
                    "-keypass",
                    cfg.key_pass,
                    "-keyalg",
                    "RSA",
                    "-keysize",
                    "2048",
                    "-validity",
                    "10000",
                    "-dname",
                    "CN=Anvil Debug,O=Anvil,C=US",
                ],
                "keytool (generate debug.keystore)",
            )

        apksigner = _require_tool(cfg, "apksigner")
        _run(
            [
                apksigner,
                "sign",
                "--ks",
                str(keystore),
                "--ks-pass",
                f"pass:{cfg.keystore_pass}",
                "--ks-key-alias",
                cfg.key_alias,
                "--key-pass",
                f"pass:{cfg.key_pass}",
                "--out",
                str(final_apk),
                str(unsigned_apk),
            ],
            "apksigner",
        )
        cache.mark_clean("package_sign", pkg_sig)

    log.success(f"Built {final_apk}" if cache.is_dirty("package_sign", pkg_sig, [final_apk]) else f"Up-to-date: {final_apk}")
    return final_apk
