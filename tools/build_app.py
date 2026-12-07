#!/usr/bin/env python3
"""Build a small macOS .app bundle around this repo.

The bundle contains only a launcher, Info.plist and the icon.  Python,
PyQt6, the engine and the models stay outside the app, so the app is a few
megabytes and the repo stays clean for GitHub.
"""

from __future__ import annotations

import os
import plistlib
import shutil
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
DIST = ROOT / "dist"
APP = DIST / "PicGen.app"
ICON = ROOT / "assets" / "PicGen.icns"
LOGO = ROOT / "assets" / "logo.png"


def python_candidates() -> list[str]:
    candidates = [
        os.environ.get("PICGEN_PYTHON"),
        str(Path.home() / ".local/share/picgen/venv/bin/python"),
        shutil.which("python3") or "",
    ]
    return [candidate for candidate in candidates if candidate]


def find_python() -> str | None:
    for candidate in python_candidates():
        path = Path(candidate)
        if not path.exists():
            continue
        try:
            subprocess.run(
                [str(path), "-c", "import PyQt6"],
                check=True,
                capture_output=True,
            )
            return str(path)
        except Exception:
            continue
    return None


def build_icon() -> None:
    script = ROOT / "tools" / "make_icon.sh"
    subprocess.run(["/bin/zsh", str(script)], check=True)


def write_launcher(python: str) -> None:
    """Compile a tiny native launcher named ``PicGen``.

    macOS takes the app-menu title from the process/executable name.  A shell
    script executed from the bundle shows up as "Python", so the bundle
    executable is a real Mach-O binary that embeds the Python interpreter and
    calls ``Py_BytesMain``.  If compiling fails, fall back to the old script
    (the app still runs, but the menu says Python).
    """
    script = ROOT / "tools" / "launcher.c"
    binary = APP / "Contents" / "MacOS" / "PicGen"

    info = subprocess.run(
        [
            python,
            "-c",
            (
                "import json, sys, sysconfig, site;"
                "print(json.dumps({"
                "'base': sys.base_prefix,"
                "'libdir': sysconfig.get_config_var('LIBDIR'),"
                "'include': sysconfig.get_config_var('INCLUDEPY'),"
                "'framework': sysconfig.get_config_var('PYTHONFRAMEWORK') or '',"
                "'site': site.getsitepackages()[0],"
                "}))"
            ),
        ],
        capture_output=True,
        text=True,
    )
    built = False
    if info.returncode == 0:
        try:
            import json

            data = json.loads(info.stdout)
            code = (
                "import sys; "
                f"sys.path[:0] = [{str(ROOT)!r}, {data['site']!r}]; "
                "from picgen.__main__ import main; main()"
            )
            c_source = script.read_text()
            c_source = c_source.replace(
                '"@PICGEN_CODE@"', f'"{c_escape(code)}"'
            )
            c_path = APP / "Contents" / "MacOS" / "launcher.c"
            c_path.write_text(c_source)

            framework_dir = str(
                Path(data["base"]).parents[2]
            )
            result = subprocess.run(
                [
                    "clang",
                    "-O2",
                    f"-I{data['include']}",
                    f"-F{framework_dir}",
                    "-framework",
                    "Python",
                    f"-Wl,-rpath,{data['libdir']}",
                    str(c_path),
                    "-o",
                    str(binary),
                ],
                capture_output=True,
                text=True,
            )
            if result.returncode != 0:
                raise RuntimeError((result.stderr or result.stdout).strip())
            c_path.unlink(missing_ok=True)
            os.chmod(binary, 0o755)
            built = True
        except Exception as exc:
            print(f"Native launcher failed ({exc}); using the shell launcher.")
            binary.unlink(missing_ok=True)

    if built:
        return

    launcher = f'''#!/bin/zsh
REPO="{ROOT}"
PY="${{PICGEN_PYTHON:-{python}}}"

if [ ! -x "$PY" ] || ! "$PY" -c 'import PyQt6' >/dev/null 2>&1; then
  for CANDIDATE in "$HOME/.local/share/picgen/venv/bin/python" /opt/homebrew/bin/python3 /usr/bin/python3; do
    if [ -x "$CANDIDATE" ] && "$CANDIDATE" -c 'import PyQt6' >/dev/null 2>&1; then
      PY="$CANDIDATE"
      break
    fi
  done
fi

if [ ! -x "$PY" ] || ! "$PY" -c 'import PyQt6' >/dev/null 2>&1; then
  osascript -e 'display alert "PicGen needs PyQt6" message "Run tools/install.sh once, then reopen PicGen."'
  exit 1
fi

export PYTHONPATH="$REPO"
cd "$REPO"
exec "$PY" -m picgen
'''
    binary.write_text(launcher)
    binary.chmod(0o755)


def c_escape(text: str) -> str:
    return text.replace("\\", "\\\\").replace('"', '\\"')


def main() -> None:
    if not LOGO.exists():
        sys.exit("assets/logo.png is missing")
    build_icon()

    python = find_python()
    if python is None:
        sys.exit(
            "Could not find a Python with PyQt6.\n"
            "Run tools/install.sh, or set PICGEN_PYTHON to a Python that has PyQt6."
        )

    if APP.exists():
        shutil.rmtree(APP)
    (APP / "Contents" / "MacOS").mkdir(parents=True)
    (APP / "Contents" / "Resources").mkdir(parents=True)

    shutil.copy2(ICON, APP / "Contents" / "Resources" / "PicGen.icns")
    shutil.copy2(LOGO, APP / "Contents" / "Resources" / "logo.png")

    info = {
        "CFBundleName": "PicGen",
        "CFBundleDisplayName": "PicGen",
        "CFBundleIdentifier": "com.sky14.picgen",
        "CFBundleVersion": "0.1.0",
        "CFBundleShortVersionString": "0.1.0",
        "CFBundlePackageType": "APPL",
        "CFBundleExecutable": "PicGen",
        "CFBundleIconFile": "PicGen.icns",
        "LSMinimumSystemVersion": "12.0",
        "NSHighResolutionCapable": True,
        "LSApplicationCategoryType": "public.app-category.graphics-design",
    }
    with open(APP / "Contents" / "Info.plist", "wb") as handle:
        plistlib.dump(info, handle)

    write_launcher(python)

    subprocess.run(
        ["codesign", "--force", "--deep", "--sign", "-", str(APP)],
        capture_output=True,
    )

    total = sum(
        path.stat().st_size for path in APP.rglob("*") if path.is_file()
    )
    print(f"Built {APP}")
    print(f"Bundle size: {total / 1e6:.1f} MB · Python: {python}")


if __name__ == "__main__":
    main()
