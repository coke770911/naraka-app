# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller 打包設定。

    pyinstaller build.spec --noconfirm

產生單一檔案 dist/NarakaStarMonitor.exe（onefile）：下載後直接執行，不需要其他檔案。
啟動時會先解壓到暫存目錄，因此比資料夾式（onedir）慢幾秒。
"""

from pathlib import Path

from PyInstaller.utils.hooks import collect_submodules

project_root = Path(SPECPATH).resolve()

# plyer 是 namespace package，各後端為動態載入，需明確收集
hiddenimports = (
    collect_submodules("plyer")
    + collect_submodules("customtkinter")
    + ["tkinter", "tkinter.ttk", "tkinter.filedialog", "tkinter.messagebox"]
)

a = Analysis(
    [str(project_root / "main.py")],
    pathex=[str(project_root)],
    binaries=[],
    # MIT 授權要求散布時附上授權全文
    datas=[(str(project_root / "LICENSE"), ".")],
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=["pytest"],
    noarchive=False,
)

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="NarakaStarMonitor",
    debug=False,
    bootloader_ignore_signals=False,
    strip=False,
    # 單一執行檔再經 UPX 壓縮容易被防毒軟體誤判，因此不使用
    upx=False,
    runtime_tmpdir=None,
    console=False,
    disable_windowed_traceback=False,
    icon=str(project_root / "assets" / "icon.ico")
    if (project_root / "assets" / "icon.ico").exists()
    else None,
)
