
# -*- mode: python ; coding: utf-8 -*-

from pathlib import Path

from PyInstaller.utils.hooks import collect_all, collect_submodules


ROOT = Path(SPECPATH).resolve()
SRC = ROOT / "src"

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
        "PySide6",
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
