
# -*- mode: python ; coding: utf-8 -*-

import sys
import tomllib
from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules


ROOT = Path(SPECPATH).resolve()
SRC = ROOT / "src"

version_resource = None
if sys.platform == "win32":
    from PyInstaller.utils.win32.versioninfo import (
        FixedFileInfo,
        StringFileInfo,
        StringStruct,
        StringTable,
        VarFileInfo,
        VarStruct,
        VSVersionInfo,
    )

    release = tomllib.loads((ROOT / "pyproject.toml").read_text(encoding="utf-8"))
    version = release["project"]["version"]
    windows_version = (*map(int, version.split(".")), 0)
    version_resource = VSVersionInfo(
        ffi=FixedFileInfo(filevers=windows_version, prodvers=windows_version),
        kids=[
            StringFileInfo([
                StringTable("040904B0", [
                    StringStruct("FileDescription", "S7VEN"),
                    StringStruct("FileVersion", version),
                    StringStruct("ProductName", "S7VEN"),
                    StringStruct("ProductVersion", version),
                ]),
            ]),
            VarFileInfo([VarStruct("Translation", [1033, 1200])]),
        ],
    )

datas = [
    (str(ROOT / "configs" / "app.yaml"), "configs"),
    (str(ROOT / "alembic.ini"), "."),
    (
        str(ROOT / "data" / "voice" / "models" / "en_US-lessac-medium.onnx"),
        "data/voice/models",
    ),
    (
        str(ROOT / "data" / "voice" / "models" / "en_US-lessac-medium.onnx.json"),
        "data/voice/models",
    ),
]

FRONTEND = SRC / "seven" / "gui" / "frontend"

datas += [
    (
        str(path),
        (Path("seven/gui/frontend") / path.relative_to(FRONTEND).parent).as_posix(),
    )
    for path in FRONTEND.rglob("*")
    if path.is_file()
    and "__pycache__" not in path.parts
    and path.suffix != ".pyc"
]

MIGRATIONS = SRC / "seven" / "core" / "database" / "migrations"

datas += [
    (
        str(path),
        (
            Path("seven/core/database/migrations")
            / path.relative_to(MIGRATIONS).parent
        ).as_posix(),
    )
    for path in MIGRATIONS.rglob("*")
    if path.is_file()
    and "__pycache__" not in path.parts
    and path.suffix != ".pyc"
    and path.name != ".gitkeep"
]

binaries = []
hiddenimports = collect_submodules("seven")

packages = [
    "dependency_injector",
    "av",
    "ctranslate2",
    "onnxruntime",
    "piper",
    "faster_whisper",
    "pythonnet",
    "clr_loader",
    "webview",
    "pystray",
    "PIL",
    "sqlalchemy",
    "alembic",
    "aiosqlite",
]

for package in packages:
    package_datas, package_binaries, package_hiddenimports = (
        collect_all(package)
    )

    datas += package_datas
    binaries += package_binaries
    hiddenimports += package_hiddenimports

hiddenimports += [
    "seven.core.database.migrations.env",
    "webview.platforms.qt",
    "PySide6.QtWebEngineWidgets",
    "clr",
    "clr_loader",
    "clr_loader.netfx",
    "clr_loader.util",
]

a = Analysis(
    [str(SRC / "seven" / "app" / "main.py")],
    pathex=[str(SRC)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[
        "PySide2",
        "PyQt5",
        "PyQt6",
        "tkinter",
        "pytest",
    ],
    noarchive=False,
    optimize=0,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="S7VEN",
    version=version_resource,
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    disable_windowed_traceback=False,
    argv_emulation=False,
    target_arch=None,
    codesign_identity=None,
    entitlements_file=None,
    icon=str(
        SRC / "seven" / "gui" / "frontend"
        / "assets" / "icons" / "s7ven-icon.ico"
    ),
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="S7VEN",
)
