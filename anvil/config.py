"""Anvil configuration and tool discovery for Termux / Linux environments."""

from __future__ import annotations

import json
import os
import shutil
import urllib.error
import urllib.request
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Dict, Optional

_PLATFORM_ZIPS: Dict[int, str] = {
    30: "https://dl.google.com/android/repository/platform-30_r03.zip",
    31: "https://dl.google.com/android/repository/platform-31_r01.zip",
    32: "https://dl.google.com/android/repository/platform-32_r01.zip",
    33: "https://dl.google.com/android/repository/platform-33_r03.zip",
    34: "https://dl.google.com/android/repository/platform-34_r03.zip",
    35: "https://dl.google.com/android/repository/platform-35_r01.zip",
}


DEFAULT_TOOLS: Dict[str, str] = {
    "aapt2": "aapt2",
    "javac": "javac",
    "kotlinc": "kotlinc",
    "d8": "d8",
    "dx": "dx",
    "apksigner": "apksigner",
    "keytool": "keytool",
    "clangxx": "clang++",
    "adb": "adb",
    "android_jar": "",
}


@dataclass
class AnvilConfig:
    app_name: str = "AnvilApp"
    package_name: str = "com.example.anvilapp"
    version_code: int = 1
    version_name: str = "1.0"
    min_sdk: int = 24
    target_sdk: int = 34
    compile_sdk: int = 34
    jobs: int = 0
    abis: list[str] = field(default_factory=lambda: ["arm64-v8a"])
    include_dirs: list[str] = field(default_factory=list)
    cui_include: str = ""
    cui_sources: list[str] = field(default_factory=list)
    jars: list[str] = field(default_factory=list)
    aars: list[str] = field(default_factory=list)
    deps: list[str] = field(default_factory=list)
    modules: list[str] = field(default_factory=list)
    kotlin_plugins: list[str] = field(default_factory=list)
    kotlin_args: list[str] = field(default_factory=list)
    ksp_processors: list[str] = field(default_factory=list)
    keystore: str = "debug.keystore"
    keystore_pass: str = "android"
    key_alias: str = "androiddebugkey"
    key_pass: str = "android"
    tools: Dict[str, str] = field(default_factory=lambda: dict(DEFAULT_TOOLS))

    @classmethod
    def load(cls, project_dir: Path) -> "AnvilConfig":
        cfg = cls()
        global_cfg = Path.home() / ".config" / "anvil" / "config.json"
        if global_cfg.is_file():
            cfg._merge_json(global_cfg)

        proj_cfg = project_dir / "anvil.json"
        if proj_cfg.is_file():
            cfg._merge_json(proj_cfg)

        return cfg

    def _merge_json(self, path: Path) -> None:
        data = json.loads(path.read_text(encoding="utf-8"))
        for key in (
            "app_name",
            "package_name",
            "version_code",
            "version_name",
            "min_sdk",
            "target_sdk",
            "compile_sdk",
            "jobs",
            "abis",
            "include_dirs",
            "cui_include",
            "cui_sources",
            "jars",
            "aars",
            "deps",
            "modules",
            "kotlin_plugins",
            "kotlin_args",
            "ksp_processors",
            "keystore",
            "keystore_pass",
            "key_alias",
            "key_pass",
        ):
            if key in data:
                setattr(self, key, data[key])
        if "tools" in data and isinstance(data["tools"], dict):
            self.tools.update(data["tools"])

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        data = {
            "app_name": self.app_name,
            "package_name": self.package_name,
            "version_code": self.version_code,
            "version_name": self.version_name,
            "min_sdk": self.min_sdk,
            "target_sdk": self.target_sdk,
            "compile_sdk": self.compile_sdk,
            "jobs": self.jobs,
            "abis": self.abis,
            "include_dirs": self.include_dirs,
            "cui_include": self.cui_include,
            "cui_sources": self.cui_sources,
            "jars": self.jars,
            "aars": self.aars,
            "deps": self.deps,
            "modules": self.modules,
            "kotlin_plugins": self.kotlin_plugins,
            "kotlin_args": self.kotlin_args,
            "ksp_processors": self.ksp_processors,
            "keystore": self.keystore,
            "keystore_pass": self.keystore_pass,
            "key_alias": self.key_alias,
            "key_pass": self.key_pass,
            "tools": self.tools,
        }
        path.write_text(json.dumps(data, indent=2) + "\n", encoding="utf-8")

    def resolve_tool(self, name: str) -> Optional[str]:
        configured = self.tools.get(name, "")
        if not configured:
            return None
        p = Path(configured)
        if p.is_file():
            return str(p)
        found = shutil.which(configured)
        if found:
            return found
        prefix = os.environ.get("PREFIX", "/data/data/com.termux/files/usr")
        termux_bin = Path(prefix) / "bin" / configured
        if termux_bin.is_file():
            return str(termux_bin)
        sdk_root = (
            os.environ.get("ANDROID_HOME")
            or os.environ.get("ANDROID_SDK_ROOT")
            or str(Path.home() / "envs" / "android-sdk")
        )
        sdk = Path(sdk_root)
        if sdk.is_dir():
            for sub in (sdk / "platform-tools", sdk / "cmdline-tools" / "latest" / "bin"):
                cand = sub / configured
                if cand.is_file():
                    return str(cand)
            bt_dir = sdk / "build-tools"
            if bt_dir.is_dir():
                for ver_dir in sorted(bt_dir.iterdir(), reverse=True):
                    cand = ver_dir / configured
                    if cand.is_file():
                        return str(cand)
        return None

    def resolve_android_jar(self) -> Optional[str]:
        configured = self.tools.get("android_jar", "")
        if configured and Path(configured).is_file():
            return configured
        env_jar = os.environ.get("ANDROID_JAR", "")
        if env_jar and Path(env_jar).is_file():
            return env_jar
        prefix = os.environ.get("PREFIX", "/data/data/com.termux/files/usr")
        sdk_root = (
            os.environ.get("ANDROID_HOME")
            or os.environ.get("ANDROID_SDK_ROOT")
            or str(Path.home() / "envs" / "android-sdk")
        )
        cached_jar = Path.home() / ".anvil" / "platforms" / f"android-{self.compile_sdk}" / "android.jar"
        candidates = [
            cached_jar,
            Path(sdk_root) / "platforms" / f"android-{self.compile_sdk}" / "android.jar",
            Path(sdk_root) / "platforms" / "android-34" / "android.jar",
            Path(prefix) / "share" / "android" / "android.jar",
            Path.home() / ".anvil" / "android.jar",
            Path("/usr/share/android-sdk/platforms/android-34/android.jar"),
        ]
        for c in candidates:
            if c.is_file():
                return str(c)

        url = _PLATFORM_ZIPS.get(self.compile_sdk)
        if url:
            print(f"▸ fetching android-{self.compile_sdk}/android.jar...")
            cached_jar.parent.mkdir(parents=True, exist_ok=True)
            tmp_zip = cached_jar.with_suffix(".zip")
            try:
                opener = urllib.request.build_opener(urllib.request.ProxyHandler({}))
                with opener.open(url, timeout=60) as resp:
                    tmp_zip.write_bytes(resp.read())
                with zipfile.ZipFile(tmp_zip, "r") as zf:
                    for name in zf.namelist():
                        if name.endswith("/android.jar") or name == "android.jar":
                            cached_jar.write_bytes(zf.read(name))
                            return str(cached_jar)
            except (urllib.error.URLError, zipfile.BadZipFile, OSError):
                pass
            finally:
                tmp_zip.unlink(missing_ok=True)
        return None
