"""Build a standalone PicGen.app with py2app.

Unlike tools/build_app.py (a thin launcher that needs the repo and venv on
disk), this bundles the picgen package, prompt skills, HELP.md and icons
inside the .app. The engine, models and the user's config stay external:
they are multi-GB and live outside the app by design.
"""

import sys
from pathlib import Path

from setuptools import setup

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))
APP = ROOT / "dist" / "PicGen.app"
DATA = "PicGenData"


def _files(folder: Path) -> list[str]:
    return [str(p) for p in sorted(folder.glob("*")) if p.is_file()]


plist = {
    "CFBundleName": "PicGen",
    "CFBundleDisplayName": "PicGen",
    "CFBundleIdentifier": "com.sky14.picgen",
    "CFBundleVersion": "0.1.0",
    "CFBundleShortVersionString": "0.1.0",
    "LSMinimumSystemVersion": "12.0",
    "NSHighResolutionCapable": True,
    "LSApplicationCategoryType": "public.app-category.graphics-design",
    "LSEnvironment": {
        "PICGEN_ROOT": str(APP / "Contents" / "Resources" / DATA),
    },
}

setup(
    name="PicGen",
    app=["tools/run_standalone.py"],
    options={
        "py2app": {
            "argv_emulation": False,
            "packages": ["picgen", "picgen.ui", "picgen.engines"],
            "excludes": ["numpy", "numpy.*"],
            "iconfile": str(ROOT / "assets" / "PicGen.icns"),
            "plist": plist,
        }
    },
    data_files=[
        (f"{DATA}/skills", _files(ROOT / "skills")),
        (f"{DATA}/docs", [str(ROOT / "docs" / "HELP.md")]),
        (f"{DATA}/assets", [str(ROOT / "assets" / "logo.png")]),
    ],
    setup_requires=["py2app"],
)