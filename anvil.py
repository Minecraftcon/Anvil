#!/usr/bin/env python3
"""Anvil CLI: No-Gradle, no-full-SDK APK builder for Termux."""

from __future__ import annotations

import argparse
import os
import subprocess
import sys
from pathlib import Path

from anvil import __version__, log
from anvil.builder import BuildError, build_project
from anvil.config import AnvilConfig
from anvil.doctor import run_doctor
from anvil.gradle_import import import_gradle_project
from anvil.templates import init_project


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="anvil",
        description="No-Gradle, no-full-SDK valid APK builder for Termux.",
    )
    parser.add_argument("--version", action="version", version=f"anvil {__version__}")
    parser.add_argument(
        "--log-level",
        choices=("quiet", "info", "debug"),
        default="info",
        help="Logging verbosity",
    )
    parser.add_argument("-v", "--verbose", action="store_true", help="Alias for --log-level debug")
    sub = parser.add_subparsers(dest="command", required=True)

    p_init = sub.add_parser("init", help="Scaffold a new Anvil Android project")
    p_init.add_argument("name", help="App / directory name")
    p_init.add_argument(
        "--lang",
        choices=("java", "kotlin", "cui"),
        default="java",
        help="Starter language template",
    )

    p_build = sub.add_parser("build", help="Build and sign an APK")
    p_build.add_argument(
        "project", nargs="?", default=".", help="Project directory (default: .)"
    )
    p_build.add_argument("--release", action="store_true", help="Enable release optimizations")
    p_build.add_argument("-j", "--jobs", type=int, default=None, help="Parallel worker count")

    p_inst = sub.add_parser("install", help="Build, install via adb, and optionally launch")
    p_inst.add_argument(
        "project", nargs="?", default=".", help="Project directory (default: .)"
    )
    p_inst.add_argument("--release", action="store_true", help="Enable release optimizations")
    p_inst.add_argument("-j", "--jobs", type=int, default=None, help="Parallel worker count")
    p_inst.add_argument("--run", action="store_true", help="Launch app after installing")

    p_doc = sub.add_parser("doctor", help="Check Termux / system build tools")
    p_doc.add_argument(
        "project", nargs="?", default=".", help="Project directory (default: .)"
    )

    p_imp = sub.add_parser("import-gradle", help="Import libs.versions.toml into anvil.json")
    p_imp.add_argument(
        "project", nargs="?", default=".", help="Gradle root directory (default: .)"
    )

    sub.add_parser("setup", help="Auto-detect tools and save ~/.config/anvil/config.json")

    args = parser.parse_args(argv)
    os.environ["ANVIL_LOG_LEVEL"] = "debug" if args.verbose else args.log_level

    if args.command == "init":
        target = Path(args.name)
        init_project(target, target.name, lang=args.lang)
        return 0
    if args.command == "doctor":
        return run_doctor(Path(args.project))
    if args.command == "import-gradle":
        import_gradle_project(Path(args.project))
        return 0
    if args.command == "setup":
        cfg = AnvilConfig.load(Path("."))
        for k in list(cfg.tools.keys()):
            if k == "android_jar":
                jar = cfg.resolve_android_jar()
                if jar:
                    cfg.tools[k] = jar
            else:
                found = cfg.resolve_tool(k)
                if found:
                    cfg.tools[k] = found
        out = Path.home() / ".config" / "anvil" / "config.json"
        cfg.save(out)
        log.success(f"Saved global config to {out}")
        return 0
    if args.command in ("build", "install"):
        if args.jobs is not None:
            os.environ["ANVIL_JOBS"] = str(args.jobs)
        try:
            proj = Path(args.project)
            apk = build_project(proj, release=args.release)
            if args.command == "install":
                log.info(f"adb install -r {apk.name}")
                res = subprocess.run(["adb", "install", "-r", str(apk)], text=True)
                if res.returncode != 0:
                    return res.returncode
                if args.run:
                    cfg = AnvilConfig.load(proj)
                    log.info(f"launching {cfg.package_name}")
                    subprocess.run(
                        ["adb", "shell", "monkey", "-p", cfg.package_name, "-c", "android.intent.category.LAUNCHER", "1"],
                        text=True,
                    )
            return 0
        except BuildError as exc:
            log.error(str(exc))
            return 1
    return 1


if __name__ == "__main__":
    raise SystemExit(main())
