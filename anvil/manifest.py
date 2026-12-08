"""AndroidManifest.xml merger for Anvil."""

from __future__ import annotations

import xml.etree.ElementTree as ET
from pathlib import Path
from typing import Iterable, Set, Tuple

ANDROID_NS = "http://schemas.android.com/apk/res/android"
ET.register_namespace("android", ANDROID_NS)

_NAME_ATTR = f"{{{ANDROID_NS}}}name"
_APP_CHILD_TAGS = ("provider", "service", "receiver", "activity", "meta-data")


def merge_manifests(
    app_manifest: Path,
    aar_manifests: Iterable[Path],
    package_name: str,
    out_manifest: Path,
) -> Path:
    """Merge AAR AndroidManifest.xml entries into app_manifest."""
    text = app_manifest.read_text(encoding="utf-8").replace(
        "${applicationId}", package_name
    )
    root = ET.fromstring(text)
    if not root.attrib.get("package"):
        root.attrib["package"] = package_name

    seen_perms: Set[str] = {
        el.attrib.get(_NAME_ATTR, "")
        for el in root.findall("uses-permission")
        if el.attrib.get(_NAME_ATTR)
    }

    app_el = root.find("application")
    seen_app_children: Set[Tuple[str, str]] = set()
    if app_el is not None:
        for child in app_el:
            name = child.attrib.get(_NAME_ATTR, "")
            if name:
                seen_app_children.add((child.tag, name))

    for m_path in aar_manifests:
        if not m_path.is_file():
            continue
        m_text = m_path.read_text(encoding="utf-8").replace(
            "${applicationId}", package_name
        )
        try:
            m_root = ET.fromstring(m_text)
        except ET.ParseError:
            continue

        for perm in m_root.findall("uses-permission"):
            pname = perm.attrib.get(_NAME_ATTR, "")
            if pname and pname not in seen_perms:
                seen_perms.add(pname)
                root.append(perm)

        m_app = m_root.find("application")
        if app_el is not None and m_app is not None:
            for child in m_app:
                if child.tag not in _APP_CHILD_TAGS:
                    continue
                cname = child.attrib.get(_NAME_ATTR, "")
                if cname == "androidx.profileinstaller.ProfileInstallerInitializer":
                    continue
                key = (child.tag, cname)
                if cname and key not in seen_app_children:
                    seen_app_children.add(key)
                    app_el.append(child)

    out_manifest.parent.mkdir(parents=True, exist_ok=True)
    ET.ElementTree(root).write(out_manifest, encoding="utf-8", xml_declaration=True)
    return out_manifest
