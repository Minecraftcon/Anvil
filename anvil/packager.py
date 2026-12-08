"""Pure-Python APK packager with 4-byte (and 4096-byte .so) zipalign."""

from __future__ import annotations

import struct
import zipfile
from pathlib import Path
from typing import Iterable, Tuple


def _write_aligned_entry(
    zf: zipfile.ZipFile,
    arcname: str,
    data: bytes,
    compress_type: int,
    alignment: int,
) -> None:
    """Write a zip entry, padding its extra field so data starts on `alignment`."""
    zinfo = zipfile.ZipInfo(filename=arcname)
    zinfo.compress_type = compress_type

    if compress_type == zipfile.ZIP_STORED and alignment > 1:
        # Local file header is 30 bytes + len(filename) + len(extra)
        # We want (current_offset + 30 + len(filename_bytes) + len(extra)) % alignment == 0
        current_offset = zf.fp.tell()  # type: ignore[union-attr]
        name_len = len(arcname.encode("utf-8"))
        base = current_offset + 30 + name_len
        pad = (alignment - (base % alignment)) % alignment
        if pad > 0:
            # Use a valid-length extra field (minimum 4 bytes for ID+size, or raw zeros
            # which zipalign itself uses for alignment padding).
            zinfo.extra = b"\x00" * pad

    zf.writestr(zinfo, data)


def package_apk(
    output_apk: Path,
    resources_ap: Path,
    dex_files: Iterable[Path],
    native_libs: Iterable[Tuple[str, Path]] = (),
    assets_dirs: Iterable[Path] = (),
) -> None:
    """Merge resources.ap_, classes*.dex, and native .so libs into an aligned APK."""
    output_apk.parent.mkdir(parents=True, exist_ok=True)

    with zipfile.ZipFile(output_apk, "w") as out_zf:
        # 1. Copy entries from aapt2's resources.ap_
        with zipfile.ZipFile(resources_ap, "r") as res_zf:
            for item in res_zf.infolist():
                data = res_zf.read(item.filename)
                if item.filename == "resources.arsc":
                    _write_aligned_entry(
                        out_zf, item.filename, data, zipfile.ZIP_STORED, 4
                    )
                else:
                    ctype = (
                        zipfile.ZIP_STORED
                        if item.compress_type == zipfile.ZIP_STORED
                        else zipfile.ZIP_DEFLATED
                    )
                    align = 4 if ctype == zipfile.ZIP_STORED else 1
                    _write_aligned_entry(out_zf, item.filename, data, ctype, align)

        # 2. Add classes*.dex
        for dex in dex_files:
            _write_aligned_entry(
                out_zf, dex.name, dex.read_bytes(), zipfile.ZIP_DEFLATED, 1
            )

        # 3. Add native libraries (uncompressed, 4096-byte page aligned for Android 15+)
        for abi, so_path in native_libs:
            arcname = f"lib/{abi}/{so_path.name}"
            _write_aligned_entry(
                out_zf, arcname, so_path.read_bytes(), zipfile.ZIP_STORED, 4096
            )

        # 4. Add assets/
        for adir in assets_dirs:
            if not adir.is_dir():
                continue
            for af in sorted(adir.rglob("*")):
                if af.is_file():
                    arcname = f"assets/{af.relative_to(adir).as_posix()}"
                    _write_aligned_entry(
                        out_zf, arcname, af.read_bytes(), zipfile.ZIP_DEFLATED, 1
                    )
