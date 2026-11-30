"""Write the app icons used by the web app manifest (standard library only).

Run once from the repository root: ``python scripts/make_icons.py``.
The icons are a green square with a white square in the middle.
"""

import struct
import zlib
from pathlib import Path

GREEN = (0x2F, 0x7D, 0x4F)
WHITE = (0xFF, 0xFF, 0xFF)
OUTPUT_DIR = Path(__file__).resolve().parent.parent / "core" / "static" / "core" / "icons"


def _chunk(tag: bytes, data: bytes) -> bytes:
    body = tag + data
    return struct.pack(">I", len(data)) + body + struct.pack(">I", zlib.crc32(body) & 0xFFFFFFFF)


def build_png(size: int) -> bytes:
    """Return the bytes of a ``size`` by ``size`` icon."""
    low, high = size * 30 // 100, size * 70 // 100
    rows = []
    for y in range(size):
        row = bytearray([0])  # filter type 0 (none)
        for x in range(size):
            inside = low <= x < high and low <= y < high
            row.extend(WHITE if inside else GREEN)
        rows.append(bytes(row))
    header = struct.pack(">IIBBBBB", size, size, 8, 2, 0, 0, 0)  # 8-bit RGB
    return (
        b"\x89PNG\r\n\x1a\n"
        + _chunk(b"IHDR", header)
        + _chunk(b"IDAT", zlib.compress(b"".join(rows), 9))
        + _chunk(b"IEND", b"")
    )


def main() -> None:
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)
    for size in (192, 512):
        (OUTPUT_DIR / f"icon-{size}.png").write_bytes(build_png(size))


if __name__ == "__main__":
    main()
