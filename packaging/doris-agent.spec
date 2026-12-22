# -*- mode: python ; coding: utf-8 -*-
# PyInstaller spec for the Doris agent (onedir console build).
# Build from the repo root: pyinstaller packaging/doris-agent.spec

import os

from PyInstaller.utils.hooks import collect_data_files, collect_submodules

repo_root = os.path.abspath(os.path.join(SPECPATH, ".."))

a = Analysis(
    [os.path.join(SPECPATH, "agent_service.py")],
    pathex=[repo_root],
    binaries=[],
    # mac_vendor_lookup may ship a bundled vendor list; harmless if empty
    datas=collect_data_files("mac_vendor_lookup"),
    # uvicorn imports its loop/protocol/lifespan implementations by string
    hiddenimports=collect_submodules("uvicorn"),
    hookspath=[],
    runtime_hooks=[],
    excludes=["tkinter", "unittest", "pydoc"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    exclude_binaries=True,
    name="doris-agent",
    debug=False,
    strip=False,
    upx=False,
    console=True,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="doris-agent",
)
