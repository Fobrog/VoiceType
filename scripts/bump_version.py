"""Synchronize VoiceType version across src/voicetype/__init__.py and packaging/setup.iss."""

from __future__ import annotations

import re
import sys
from pathlib import Path

SEMVER_RE = re.compile(r"^\d+\.\d+\.\d+$")


def bump_files(new_version: str, init_path: Path, iss_path: Path) -> None:
    new_version = new_version.strip().lstrip("vV")
    if not SEMVER_RE.match(new_version):
        raise ValueError(f"Invalid version '{new_version}' (expected X.Y.Z, e.g. 1.2.2)")

    init_text = init_path.read_text(encoding="utf-8")
    new_init, count_init = re.subn(
        r'APP_VERSION\s*=\s*"[^"]+"',
        f'APP_VERSION = "{new_version}"',
        init_text,
    )
    if count_init != 1:
        raise RuntimeError(f"Expected 1 APP_VERSION match in {init_path}, found {count_init}")
    init_path.write_text(new_init, encoding="utf-8")

    iss_text = iss_path.read_text(encoding="utf-8-sig")
    new_iss, count_iss = re.subn(
        r'#define MyAppVersion "[^"]+"',
        f'#define MyAppVersion "{new_version}"',
        iss_text,
    )
    if count_iss != 1:
        raise RuntimeError(f"Expected 1 MyAppVersion match in {iss_path}, found {count_iss}")
    # Inno Setup requires UTF-8 with BOM + Windows CRLF for Cyrillic messages
    iss_path.write_text(new_iss, encoding="utf-8-sig", newline="\r\n")


def main() -> int:
    if len(sys.argv) < 2:
        print("Usage: python scripts/bump_version.py <X.Y.Z>", file=sys.stderr)
        return 1
    root = Path(__file__).resolve().parent.parent
    bump_files(
        sys.argv[1],
        root / "src" / "voicetype" / "__init__.py",
        root / "packaging" / "setup.iss",
    )
    print(f"Updated version to {sys.argv[1].strip().lstrip('vV')} in __init__.py and setup.iss")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
