# -*- mode: python ; coding: utf-8 -*-
import os

from PyInstaller.utils.hooks import collect_all, collect_submodules, copy_metadata

# The package as data, minus bytecode and backups.
datas = [
    (os.path.join(root, f), os.path.join('grandorgue_mcp', os.path.relpath(root, 'src/grandorgue_mcp')))
    for root, dirs, files in os.walk('src/grandorgue_mcp')
    if '__pycache__' not in root
    for f in files
    if not f.endswith(('.pyc', '.bak'))
]
for _dist in ('fastmcp', 'fastapi', 'mcp', 'prefab_ui'):
    datas += copy_metadata(_dist)
_ca_datas, _ca_bins, _ca_hidden = collect_all('cachetools')

a = Analysis(
    ['run_server.py'],
    pathex=['src'],
    binaries=_ca_bins,
    datas=datas + _ca_datas,
    hiddenimports=[
        'uvicorn.logging', 'uvicorn.loops.asyncio', 'uvicorn.lifespan.on',
        'uvicorn.protocols.http.h11_impl', 'uvicorn.protocols.http.httptools_impl',
        # TAURI_PRODUCTION_PITFALLS.md section E
        '_strptime', '_datetime', 'joserfc', 'joserfc.jwk', 'joserfc.jwt',
        # mido picks its MIDI backend by name at runtime
        'mido.backends.rtmidi', 'rtmidi',
    ] + _ca_hidden + collect_submodules('grandorgue_mcp') + collect_submodules('key_value'),
    excludes=[
        'tkinter', 'setuptools', 'pip', 'wheel', 'test', 'tests', '_distutils_hack',
        # Dev-only
        'playwright', 'pytest', 'PIL', 'pywinauto', 'pytesseract', 'comtypes',
    ],
    noarchive=True,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz, a.scripts, a.binaries, a.datas,
    name='grandorgue-mcp-backend',
    debug=False, strip=False, upx=False, runtime_tmpdir=None,
    # A console exe: stdio for AI clients needs the pipes. The Tauri shell starts it
    # with CREATE_NO_WINDOW, so no window appears there.
    console=True,
)
