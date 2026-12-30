"""Fast Windows GPU vendor & Vulkan capability detection (NVIDIA, AMD Radeon, Intel Arc/Iris)."""

from __future__ import annotations

import ctypes
from dataclasses import dataclass
import sys
from typing import List

_DISPLAY_CLASS_KEY = r"SYSTEM\CurrentControlSet\Control\Class\{4d36e968-e325-11ce-bfc1-08002be10318}"
_VIRTUAL_MARKERS = ("microsoft basic", "virtual", "vmware", "parsec", "citrix", "remote", "idd ")


@dataclass(frozen=True)
class GPUInfo:
    names: tuple[str, ...]
    has_nvidia: bool
    has_amd: bool
    has_intel: bool
    has_vulkan: bool

    @property
    def primary_name(self) -> str:
        return self.names[0] if self.names else ""

    @property
    def has_non_nvidia_gpu(self) -> bool:
        return self.has_amd or self.has_intel

    @property
    def recommended_device(self) -> str:
        if self.has_nvidia:
            return "cuda"
        if self.has_vulkan and (self.has_amd or self.has_intel):
            return "vulkan"
        return "cpu"


def vulkan_loader_available() -> bool:
    """Check whether Windows has a Vulkan ICD loader (vulkan-1.dll) installed by GPU drivers."""
    if sys.platform != "win32":
        return False
    try:
        ctypes.WinDLL("vulkan-1.dll")
        return True
    except OSError:
        return False


def list_gpu_names() -> List[str]:
    """Read physical GPU names directly from Windows display adapter registry (<1 ms, zero subprocesses)."""
    if sys.platform != "win32":
        return []
    try:
        import winreg
    except ImportError:
        return []

    found: List[str] = []
    seen: set[str] = set()
    try:
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, _DISPLAY_CLASS_KEY) as root:
            idx = 0
            while True:
                try:
                    subname = winreg.EnumKey(root, idx)
                    idx += 1
                except OSError:
                    break
                if not subname.isdigit():
                    continue
                try:
                    with winreg.OpenKey(root, subname) as sub:
                        desc, _ = winreg.QueryValueEx(sub, "DriverDesc")
                        name = str(desc).strip()
                        low = name.lower()
                        if name and not any(v in low for v in _VIRTUAL_MARKERS) and low not in seen:
                            seen.add(low)
                            found.append(name)
                except OSError:
                    continue
    except OSError:
        pass
    return found


def detect_gpus() -> GPUInfo:
    """Inspect installed GPUs and Vulkan support on this PC."""
    names = list_gpu_names()
    low_all = " | ".join(names).lower()
    has_nvidia = any(k in low_all for k in ("nvidia", "geforce", "rtx", "gtx", "quadro"))
    has_amd = any(k in low_all for k in ("amd", "radeon", "ati "))
    has_intel = any(k in low_all for k in ("intel", "arc", "iris", "uhd graphics", "hd graphics"))
    has_vulkan = vulkan_loader_available()
    return GPUInfo(
        names=tuple(names),
        has_nvidia=has_nvidia,
        has_amd=has_amd,
        has_intel=has_intel,
        has_vulkan=has_vulkan,
    )
