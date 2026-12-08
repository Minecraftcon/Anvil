"""Project scaffolding templates for Anvil (Java, Kotlin, CUi)."""

from __future__ import annotations

from pathlib import Path

from .config import AnvilConfig

MANIFEST_TEMPLATE = """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:android="http://schemas.android.com/apk/res/android"
    package="{package_name}"
    android:versionCode="1"
    android:versionName="1.0">

    <application android:label="{app_name}">
        <activity
            android:name=".MainActivity"
            android:exported="true">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
        </activity>
    </application>
</manifest>
"""

JAVA_ACTIVITY = """package {package_name};

import android.app.Activity;
import android.os.Bundle;
import android.widget.TextView;

public class MainActivity extends Activity {{
    @Override
    protected void onCreate(Bundle savedInstanceState) {{
        super.onCreate(savedInstanceState);
        TextView tv = new TextView(this);
        tv.setText("Built with Anvil");
        setContentView(tv);
    }}
}}
"""

KOTLIN_ACTIVITY = """package {package_name}

import android.app.Activity
import android.os.Bundle
import android.widget.TextView

class MainActivity : Activity() {{
    override fun onCreate(savedInstanceState: Bundle?) {{
        super.onCreate(savedInstanceState)
        val tv = TextView(this)
        tv.text = "Built with Anvil (Kotlin)"
        setContentView(tv)
    }}
}}
"""


def init_project(target_dir: Path, app_name: str, lang: str = "java") -> None:
    package_name = f"com.anvil.{app_name.lower().replace('-', '_')}"
    target_dir.mkdir(parents=True, exist_ok=True)

    cfg = AnvilConfig(app_name=app_name, package_name=package_name)
    cfg.save(target_dir / "anvil.json")

    (target_dir / "AndroidManifest.xml").write_text(
        MANIFEST_TEMPLATE.format(package_name=package_name, app_name=app_name),
        encoding="utf-8",
    )

    (target_dir / "res" / "values").mkdir(parents=True, exist_ok=True)
    (target_dir / "res" / "values" / "strings.xml").write_text(
        f'<resources>\n    <string name="app_name">{app_name}</string>\n</resources>\n',
        encoding="utf-8",
    )

    pkg_path = target_dir / "src" / Path(*package_name.split("."))
    pkg_path.mkdir(parents=True, exist_ok=True)

    if lang == "kotlin":
        (pkg_path / "MainActivity.kt").write_text(
            KOTLIN_ACTIVITY.format(package_name=package_name), encoding="utf-8"
        )
    else:
        (pkg_path / "MainActivity.java").write_text(
            JAVA_ACTIVITY.format(package_name=package_name), encoding="utf-8"
        )

    if lang == "cui":
        (target_dir / "jni").mkdir(parents=True, exist_ok=True)
        (target_dir / "jni" / "main.cpp").write_text(
            '// CUi / JNI entry point\n#include <jni.h>\n', encoding="utf-8"
        )

    print(f"[anvil] Initialized {lang} project in {target_dir}")
