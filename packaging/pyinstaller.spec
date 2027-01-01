# -*- mode: python ; coding: utf-8 -*-
"""PyInstaller spec for VoiceType (compact CPU-ready bundle; CUDA DLLs downloaded on demand)."""

import re
from pathlib import Path
from PyInstaller.utils.hooks import (
    collect_data_files,
    collect_dynamic_libs,
    collect_submodules,
    copy_metadata,
)
from PyInstaller.utils.win32.versioninfo import (
    FixedFileInfo,
    StringFileInfo,
    StringStruct,
    StringTable,
    VSVersionInfo,
    VarFileInfo,
    VarStruct,
)

ROOT = Path(SPECPATH).resolve().parent
SRC = ROOT / "src"
ICON = str(Path(SPECPATH).resolve() / "icon.ico")


def _read_app_version() -> tuple[str, tuple[int, int, int, int]]:
    init_text = (SRC / "voicetype" / "__init__.py").read_text(encoding="utf-8")
    m = re.search(r'APP_VERSION\s*=\s*"([^"]+)"', init_text)
    ver_str = m.group(1).strip() if m else "1.0.0"
    nums = [int(n) for n in re.findall(r"\d+", ver_str)][:4]
    while len(nums) < 4:
        nums.append(0)
    return ver_str, (nums[0], nums[1], nums[2], nums[3])


_VER_STR, _VER_TUPLE = _read_app_version()
_VERSION_INFO = VSVersionInfo(
    ffi=FixedFileInfo(
        filevers=_VER_TUPLE,
        prodvers=_VER_TUPLE,
        mask=0x3F,
        flags=0x0,
        OS=0x40004,
        fileType=0x1,
        subtype=0x0,
        date=(0, 0),
    ),
    kids=[
        StringFileInfo(
            [
                StringTable(
                    "040904B0",
                    [
                        StringStruct("CompanyName", "VoiceType"),
                        StringStruct("FileDescription", "VoiceType — Offline Voice Typing for Windows"),
                        StringStruct("FileVersion", ".".join(str(x) for x in _VER_TUPLE)),
                        StringStruct("InternalName", "VoiceType"),
                        StringStruct("LegalCopyright", "VoiceType Open Source Project"),
                        StringStruct("OriginalFilename", "VoiceType.exe"),
                        StringStruct("ProductName", "VoiceType"),
                        StringStruct("ProductVersion", _VER_STR),
                    ],
                )
            ]
        ),
        VarFileInfo([VarStruct("Translation", [1033, 1200])]),
    ],
)

datas = []
binaries = []
hiddenimports = [
    "pynput.keyboard._win32",
    "pynput.mouse._win32",
    "win32clipboard",
    "win32con",
    "win32com.client",
    "pythoncom",
    "pywintypes",
]

for pkg in ("faster_whisper", "ctranslate2", "onnxruntime", "onnx_asr", "sounddevice", "tokenizers", "hf_xet"):
    datas += collect_data_files(pkg)
    binaries += collect_dynamic_libs(pkg)

# Bundle .dist-info package metadata so libraries calling importlib.metadata.version(...)
# at import/load time (e.g. onnx-asr, httpx2, httpcore2, huggingface_hub, tqdm, onnxruntime)
# never fail with PackageNotFoundError inside the frozen PyInstaller bundle.
for _dist in ("onnx-asr", "onnxruntime", "faster-whisper", "ctranslate2", "huggingface_hub", "tqdm", "numpy"):
    datas += copy_metadata(_dist)

for _opt_dist in (
    "hf-xet",
    "tokenizers",
    "httpx2",
    "httpcore2",
    "httpx",
    "httpcore",
    "fsspec",
    "filelock",
    "click",
    "PyYAML",
    "sounddevice",
):
    try:
        datas += copy_metadata(_opt_dist)
    except Exception:
        pass

hiddenimports += collect_submodules("faster_whisper")
hiddenimports += collect_submodules("ctranslate2")
hiddenimports += collect_submodules("onnx_asr")


def _is_nvidia_cuda_dll(entry):
    name = str(entry[0]).lower()
    src = str(entry[1]).lower()
    return (
        "\\nvidia\\" in src
        or "/nvidia/" in src
        or name.startswith("cublas")
        or name.startswith("cudnn")
        or name.startswith("nvrtc")
        or name.startswith("nvblas")
    )


binaries = [b for b in binaries if not _is_nvidia_cuda_dll(b)]

excludes = [
    "nvidia",
    "nvidia.cublas",
    "nvidia.cudnn",
    "nvidia.cuda_nvrtc",
    "tkinter",
    "unittest",
    "pytest",
    "IPython",
    "jupyter",
    "matplotlib",
    "scipy",
    "pandas",
    "PIL",
    "PySide6.QtWebEngineCore",
    "PySide6.QtWebEngineWidgets",
    "PySide6.QtQml",
    "PySide6.QtQuick",
    "PySide6.Qt3DCore",
    "PySide6.QtMultimedia",
    "PySide6.QtSql",
    "PySide6.QtNetwork",
    "PySide6.QtOpenGL",
    "PySide6.QtPrintSupport",
    "PySide6.QtSvg",
    "PySide6.QtTest",
]

a = Analysis(
    [str(SRC / "main.py")],
    pathex=[str(SRC)],
    binaries=binaries,
    datas=datas,
    hiddenimports=hiddenimports,
    hookspath=[],
    hooksconfig={},
    runtime_hooks=[],
    excludes=excludes,
    noarchive=False,
    optimize=0,
)

def _is_unused_binary(entry) -> bool:
    name = Path(str(entry[0])).name.lower()
    return (
        _is_nvidia_cuda_dll(entry)
        or name == "libportaudio.dylib"
        or "portaudio32bit" in name
        or "portaudioarm64" in name
    )


_KEEP_QT_LANGS = (
    "_en.qm",
    "_ru.qm",
    "_uk.qm",
    "_es.qm",
    "_de.qm",
    "_fr.qm",
    "_pt_br.qm",
    "_zh_cn.qm",
    "_ja.qm",
    "_tr.qm",
)


def _is_unused_data(entry) -> bool:
    dest = str(entry[0]).replace("/", "\\").lower()
    name = Path(dest).name.lower()
    if _is_unused_binary(entry):
        return True
    if "\\pyside6\\translations\\" in dest and name.endswith(".qm"):
        return not any(name.endswith(sfx) for sfx in _KEEP_QT_LANGS)
    return False


a.binaries = [b for b in a.binaries if not _is_unused_binary(b)]
a.datas = [d for d in a.datas if not _is_unused_data(d)]

pyz = PYZ(a.pure)

exe = EXE(
    pyz,
    a.scripts,
    [],
    exclude_binaries=True,
    name="VoiceType",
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
    icon=ICON,
    version=_VERSION_INFO,
)

coll = COLLECT(
    exe,
    a.binaries,
    a.datas,
    strip=False,
    upx=False,
    upx_exclude=[],
    name="VoiceType",
)
