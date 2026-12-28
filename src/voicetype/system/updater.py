"""GitHub Releases auto-updater for VoiceType."""

from __future__ import annotations

import json
import logging
import re
import subprocess
import tempfile
import urllib.request
from dataclasses import dataclass
from pathlib import Path
from typing import Callable, Optional, Tuple

log = logging.getLogger("voicetype.updater")


@dataclass
class UpdateInfo:
    version: str
    tag: str
    download_url: str
    asset_name: str
    size_bytes: int
    notes: str
    release_url: str


def parse_version(ver: str) -> Tuple[int, ...]:
    nums = re.findall(r"\d+", ver or "")
    return tuple(int(n) for n in nums) if nums else (0,)


def is_newer_version(latest: str, current: str) -> bool:
    a = parse_version(latest)
    b = parse_version(current)
    max_len = max(len(a), len(b))
    a_pad = a + (0,) * (max_len - len(a))
    b_pad = b + (0,) * (max_len - len(b))
    return a_pad > b_pad


def check_for_update(repo: str, current_version: str) -> Optional[UpdateInfo]:
    """Query GitHub Releases API for a newer VoiceType_Setup.exe release.

    `repo` format: "owner/repo-name" (e.g. "fobrog/VoiceType").
    """
    repo = repo.strip().strip("/")
    if not repo or "/" not in repo:
        return None

    url = f"https://api.github.com/repos/{repo}/releases/latest"
    req = urllib.request.Request(
        url,
        headers={
            "Accept": "application/vnd.github+json",
            "User-Agent": f"VoiceType/{current_version}",
        },
    )
    with urllib.request.urlopen(req, timeout=10) as resp:
        data = json.loads(resp.read().decode("utf-8"))

    tag = str(data.get("tag_name") or "").strip()
    latest_ver = tag.lstrip("vV")
    if not latest_ver or not is_newer_version(latest_ver, current_version):
        return None

    assets = data.get("assets") or []
    chosen = None
    for asset in assets:
        name = str(asset.get("name") or "")
        if name.lower() == "voicetype_setup.exe":
            chosen = asset
            break
    if chosen is None:
        for asset in assets:
            name = str(asset.get("name") or "")
            if name.lower().endswith(".exe"):
                chosen = asset
                break
    if chosen is None:
        return None

    return UpdateInfo(
        version=latest_ver,
        tag=tag,
        download_url=str(chosen["browser_download_url"]),
        asset_name=str(chosen["name"]),
        size_bytes=int(chosen.get("size") or 0),
        notes=str(data.get("body") or "").strip(),
        release_url=str(data.get("html_url") or f"https://github.com/{repo}/releases/latest"),
    )


def download_and_launch_installer(
    info: UpdateInfo,
    on_progress: Optional[Callable[[int], None]] = None,
) -> Path:
    """Download the new VoiceType_Setup.exe into %TEMP% and run silent Inno Setup upgrade."""
    safe_ver = re.sub(r"[^0-9A-Za-z._-]", "_", info.version)
    dest = Path(tempfile.gettempdir()) / f"VoiceType_Setup_{safe_ver}.exe"

    req = urllib.request.Request(
        info.download_url,
        headers={"User-Agent": f"VoiceType/{info.version}"},
    )
    with urllib.request.urlopen(req, timeout=60) as resp:
        total = int(resp.headers.get("Content-Length") or info.size_bytes or 0)
        done = 0
        last_pct = -1
        with open(dest, "wb") as out:
            while True:
                chunk = resp.read(1024 * 256)
                if not chunk:
                    break
                out.write(chunk)
                done += len(chunk)
                if total > 0 and on_progress:
                    pct = int(done * 100 / total)
                    if pct != last_pct:
                        last_pct = pct
                        on_progress(pct)

    creationflags = subprocess.DETACHED_PROCESS | subprocess.CREATE_NEW_PROCESS_GROUP
    subprocess.Popen(
        [
            str(dest),
            "/SILENT",
            "/CLOSEAPPLICATIONS",
            "/RESTARTAPPLICATIONS",
            "/NORESTART",
        ],
        creationflags=creationflags,
        close_fds=True,
    )
    return dest
