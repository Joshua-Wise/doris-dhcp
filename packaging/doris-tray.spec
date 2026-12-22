# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for the Doris tray helper (onefile windowed build).
# Build from the repo root: pyinstaller packaging/doris-tray.spec

import os

repo_root = os.path.abspath(os.path.join(SPECPATH, ".."))

a = Analysis(
    [os.path.join(repo_root, "tray", "doris_tray.py")],
    pathex=[repo_root],
    binaries=[],
    datas=[],
    hiddenimports=[],
    hookspath=[],
    runtime_hooks=[],
    excludes=["unittest", "pydoc"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    name="doris-tray",
    debug=False,
    strip=False,
    upx=False,
    console=False,
)
