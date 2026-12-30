"""Generate a crisp multi-size Windows .ico icon for VoiceType matching the runtime vector icon."""

from __future__ import annotations

import struct
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / "src"
if str(SRC) not in sys.path:
    sys.path.insert(0, str(SRC))

from PySide6.QtCore import QBuffer, QIODevice  # noqa: E402
from PySide6.QtGui import QGuiApplication  # noqa: E402

from voicetype.ui.icons import render_app_image  # noqa: E402

OUT_PATH = Path(__file__).resolve().parent / "icon.ico"
SIZES = (16, 24, 32, 48, 64, 128, 256)


def _image_to_png_bytes(size: int) -> bytes:
    img = render_app_image(size, accent_hex="#5B5FF6")
    buf = QBuffer()
    buf.open(QIODevice.OpenModeFlag.WriteOnly)
    img.save(buf, "PNG")
    data = bytes(buf.data())
    buf.close()
    return data


def _pack_ico(entries: list[tuple[int, bytes]]) -> bytes:
    count = len(entries)
    header = struct.pack("<HHH", 0, 1, count)
    dir_size = 6 + 16 * count
    offset = dir_size
    dir_chunks: list[bytes] = []
    img_chunks: list[bytes] = []
    for sz, png in entries:
        dim = 0 if sz >= 256 else sz
        dir_chunks.append(struct.pack("<BBBBHHII", dim, dim, 0, 0, 1, 32, len(png), offset))
        img_chunks.append(png)
        offset += len(png)
    return header + b"".join(dir_chunks) + b"".join(img_chunks)


def main() -> None:
    app = QGuiApplication.instance() or QGuiApplication(sys.argv)  # noqa: F841
    entries = [(sz, _image_to_png_bytes(sz)) for sz in SIZES]
    OUT_PATH.write_bytes(_pack_ico(entries))
    print(f"Saved icon: {OUT_PATH} ({OUT_PATH.stat().st_size} bytes, sizes={SIZES})")


if __name__ == "__main__":
    main()
