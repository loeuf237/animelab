# -*- mode: python ; coding: utf-8 -*-
import os
from pathlib import Path
import shutil
import sys
from PyInstaller.utils.hooks import collect_data_files, collect_dynamic_libs, collect_submodules

project = Path(SPECPATH)
sys.path.insert(0, str(project))
from animelab import __version__
frontend = project / 'frontend' / 'dist'
if not (frontend / 'index.html').is_file():
    raise RuntimeError('Build the Vue frontend before packaging AnimeLab')
datas = [(str(project / 'animelab' / 'static'), 'animelab/static'),
         (str(project / 'animelab' / 'locales'), 'animelab/locales'),
         (str(project / 'animelab' / 'sources_catalog'), 'animelab/sources_catalog'),
         (str(frontend), 'frontend/dist'),
         (str(project / 'LICENSE'), '.'),
         (str(project / 'NOTICE'), '.'),
         (str(project / 'docs/licenses'), 'third-party-licenses/Qt'),
         (str(project / 'docs/branding/animelab.ico'), 'desktop-assets'),
         (str(project / 'animelab/desktop/panel.html'), 'animelab/desktop'),
         (str(project / 'animelab/desktop/panel.js'), 'animelab/desktop'),
         (str(project / 'animelab/desktop/panel.css'), 'animelab/desktop'),
         (str(project / 'animelab/desktop/linux_gtk_window.py'), 'animelab/desktop'),
         (str(project / 'animelab/desktop/linux_verification_webview.py'), 'animelab/desktop'),
         (str(project / 'animelab/shared/web'), 'animelab/shared/web'),
         (str(project / 'animelab/services/extensions/seanime/seanime_shim.js'), 'animelab/services/extensions/seanime'),
         (str(project / 'docs' / 'desktop-distribution.md'), '.')]
datas += collect_data_files('PySide6', includes=['*.json', 'Qt/translations/qtbase_fr.qm'])
datas += collect_data_files('webview') + collect_data_files('curl_cffi') + collect_data_files('py_mini_racer')
metadata = project / 'build' / 'release-metadata'
if metadata.exists(): datas.append((str(metadata), 'release-metadata'))
# Desktop Anikku JVM runtime is downloaded on demand into ~/.animan/runtime/ by default
# (0 MB bundled). Pass ANIMELAB_BUNDLE_JVM_RUNTIME=1 only for explicit offline dev builds.
if os.getenv('ANIMELAB_BUNDLE_JVM_RUNTIME', '').strip().lower() in ('1', 'true', 'yes'):
    jvm_runtime_dir = project / 'runtime'
    if jvm_runtime_dir.exists() and (jvm_runtime_dir / 'animelab-desktop-extension-runtime.jar').is_file():
        datas.append((str(jvm_runtime_dir), 'runtime'))
binaries = collect_dynamic_libs('curl_cffi') + collect_dynamic_libs('py_mini_racer')
if sys.platform == 'win32':
    # Python 3.15 stable-ABI extensions (curl_cffi's abi3/abi3t `_wrapper.pyd`) import
    # `python3t.dll` / `python3.dll`. On Windows CPython 3.15, `python3t.dll` lives under
    # `<base_prefix>\abi3t-compat\`, which PyInstaller does not automatically discover.
    base_prefix = Path(sys.base_prefix)
    for rel in ('python3.dll', 'python3t.dll', 'abi3t-compat/python3t.dll'):
        candidate = base_prefix / rel
        if candidate.is_file():
            binaries.append((str(candidate), '.'))
            if '/' in rel:
                binaries.append((str(candidate), str(Path(rel).parent)))
for name in ('ffmpeg', 'ffprobe'):
    source = os.getenv('ANIMAN_' + name.upper() + '_BINARY') or shutil.which(name)
    if not source: raise RuntimeError(f'{name} must be available at build time')
    binaries.append((str(Path(source).resolve()), 'bin'))
hiddenimports = ['uvicorn.logging', 'uvicorn.loops.auto', 'uvicorn.loops.asyncio',
    'uvicorn.protocols.http.h11_impl', 'uvicorn.protocols.websockets.websockets_impl',
    'uvicorn.lifespan.on', 'sqlalchemy.dialects.sqlite', 'yt_dlp', '_cffi_backend', 'PySide6.QtWidgets']
hiddenimports += collect_submodules('animelab.api')
hiddenimports += collect_submodules('animelab.core')
hiddenimports += collect_submodules('animelab.db')
hiddenimports += collect_submodules('animelab.media')
hiddenimports += collect_submodules('animelab.models')
hiddenimports += collect_submodules('animelab.ports')
hiddenimports += collect_submodules('animelab.errors')
hiddenimports += collect_submodules('animelab.i18n')
hiddenimports += collect_submodules('animelab.routers')
hiddenimports += collect_submodules('animelab.security')
hiddenimports += collect_submodules('animelab.services')
hiddenimports += [
    'py_mini_racer',
    'structlog',
    'bs4',
    'soupsieve',
    'lxml',
    'httpx',
    'curl_cffi',
    'cryptography',
    'uvicorn',
    'sqlalchemy',
]
if sys.platform == 'win32':
    hiddenimports += [
        'webview.platforms.edgechromium',
        'webview.platforms.winforms',
        'animelab.desktop.windows_verification_webview',
    ]
elif sys.platform == 'darwin':
    hiddenimports += ['webview.platforms.cocoa']
else:
    hiddenimports += ['webview.platforms.gtk']
a = Analysis([str(project / 'desktop.py')], pathex=[str(project)], binaries=binaries,
    datas=datas, hiddenimports=hiddenimports,
    # Avoid copying every icon/theme installed on the build machine into releases.
    hooksconfig={'gi': {'icons': ['Adwaita', 'hicolor'], 'themes': ['Adwaita'], 'languages': ['en', 'fr']}},
    excludes=['pytest', 'matplotlib', 'numpy', 'pandas', 'scipy',
              'PyQt5', 'PyQt6', 'PySide2', 'tkinter', 'webview.platforms.qt', 'PySide6.QtWebEngineCore',
              'PySide6.QtWebEngineWidgets', 'PySide6.QtQml', 'PySide6.QtQuick', 'cefpython3'], noarchive=False)
pyz = PYZ(a.pure)
exe = EXE(pyz, a.scripts, [], exclude_binaries=True, name='AnimeLab',
    icon=str(project / 'docs/branding/animelab.ico') if sys.platform == 'win32' else None,
    console=sys.platform not in ('win32', 'darwin'), upx=False,
    target_arch=None, codesign_identity=None, entitlements_file=None)
coll = COLLECT(exe, a.binaries, a.datas, name='AnimeLab', strip=False, upx=False)
if sys.platform == 'darwin':
    app = BUNDLE(coll, name='AnimeLab.app', icon=str(project / 'docs/branding/animelab.icns'), bundle_identifier='com.animan.desktop',
        info_plist={'CFBundleShortVersionString':__version__, 'CFBundleVersion':__version__,
                    'NSHighResolutionCapable':True})
