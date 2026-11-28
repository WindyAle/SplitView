import sys
import tkinter
from importlib.metadata import distribution
from pathlib import Path


project_root = Path(SPECPATH).resolve().parent
pyinstaller_distribution = distribution("PyInstaller")
license_entry = next(
    (
        file
        for file in pyinstaller_distribution.files or ()
        if file.name == "COPYING.txt"
    ),
    None,
)
if license_entry is None:
    raise FileNotFoundError("PyInstaller's COPYING.txt was not found.")
pyinstaller_license = Path(
    pyinstaller_distribution.locate_file(license_entry)
)
tk_version = tkinter.Tcl().eval("info tclversion")
license_files = (
    (project_root / "LICENSE", "licenses/SplitView"),
    (Path(sys.base_prefix) / "LICENSE.txt", "licenses/Python"),
    (
        Path(sys.base_prefix) / "tcl" / f"tk{tk_version}" / "license.terms",
        "licenses/Tcl-Tk",
    ),
    (pyinstaller_license, "licenses/PyInstaller"),
)
for license_path, _ in license_files:
    if not license_path.is_file():
        raise FileNotFoundError(license_path)

a = Analysis(
    [str(project_root / "src" / "splitview" / "__main__.py")],
    pathex=[str(project_root / "src")],
    binaries=[],
    datas=[(str(path), destination) for path, destination in license_files],
    hiddenimports=[],
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=[],
    noarchive=False,
    optimize=0,
)
pyz = PYZ(a.pure)
exe = EXE(
    pyz,
    a.scripts,
    a.binaries,
    a.datas,
    [],
    name="SplitView",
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
)