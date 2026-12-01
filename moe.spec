# -*- mode: python ; coding: utf-8 -*-
from pathlib import Path

root = Path(SPECPATH)
webview_lib = Path(__import__("webview").__file__).resolve().parent / "lib"
binaries = [
    (str(webview_lib / "Microsoft.Web.WebView2.Core.dll"), "."),
    (str(webview_lib / "Microsoft.Web.WebView2.WinForms.dll"), "."),
    (str(webview_lib / "WebBrowserInterop.x64.dll"), "."),
    (str(webview_lib / "runtimes" / "win-x64" / "native" / "WebView2Loader.dll"), "."),
]
datas = [
    (str(root / "index.html"), "."),
    (str(root / "иконка.ico"), "."),
    (str(root / "фон-сталь.jpg"), "."),
    (str(root / "fonts"), "fonts"),
    (str(root / "icons"), "icons"),
    (str(root / "VERSION"), "."),
    (str(root / "README.md"), "."),
]
a = Analysis(
    ["server.py"],
    pathex=[str(root)],
    binaries=binaries,
    datas=datas,
    hiddenimports=["webview", "clr", "tkinter"],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="Моё наследие",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    upx=False,
    console=False,
    icon=str(root / "иконка.ico"),
)
coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    name="app",
)
