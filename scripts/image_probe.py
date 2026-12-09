"""Minimal, dependency-free image dimension probe.

JPEG is the archive format, but PNG/WebP/GIF are accepted so the same probe can
validate fixtures and any future converted assets.  The parser reads only the
headers needed for dimensions; it never decodes pixel data.
"""

from __future__ import annotations

import struct
from pathlib import Path

_JPEG_SOF = {
    0xC0,
    0xC1,
    0xC2,
    0xC3,
    0xC5,
    0xC6,
    0xC7,
    0xC9,
    0xCA,
    0xCB,
    0xCD,
    0xCE,
    0xCF,
}


def detect_format(path: str | Path) -> str | None:
    try:
        with Path(path).open("rb") as handle:
            head = handle.read(16)
    except OSError:
        return None
    if head.startswith(b"\xff\xd8\xff"):
        return "jpeg"
    if head.startswith(b"\x89PNG\r\n\x1a\n"):
        return "png"
    if head[:4] == b"RIFF" and head[8:12] == b"WEBP":
        return "webp"
    if head[:6] in (b"GIF87a", b"GIF89a"):
        return "gif"
    return None


def image_dimensions(path: str | Path) -> tuple[int, int] | None:
    """Return ``(width, height)`` or ``None`` when the header is unusable."""
    target = Path(path)
    fmt = detect_format(target)
    try:
        if fmt == "jpeg":
            return _jpeg_dimensions(target)
        if fmt == "png":
            return _png_dimensions(target)
        if fmt == "webp":
            return _webp_dimensions(target)
        if fmt == "gif":
            return _gif_dimensions(target)
    except (OSError, struct.error, ValueError):
        return None
    return None


def _jpeg_dimensions(path: Path) -> tuple[int, int] | None:
    with path.open("rb") as handle:
        if handle.read(2) != b"\xff\xd8":
            return None
        while True:
            marker = handle.read(2)
            if len(marker) < 2 or marker[0] != 0xFF:
                return None
            code = marker[1]
            while code == 0xFF:  # fill bytes before a marker
                byte = handle.read(1)
                if not byte:
                    return None
                code = byte[0]
            if code in (0xD8, 0xD9):
                continue
            if code in (0xDA, 0xDB):  # start of scan / DQT without dimensions
                if code == 0xDA:
                    return None
            length_raw = handle.read(2)
            if len(length_raw) < 2:
                return None
            length = struct.unpack(">H", length_raw)[0]
            if length < 2:
                return None
            if code in _JPEG_SOF:
                data = handle.read(5)
                if len(data) < 5:
                    return None
                height = struct.unpack(">H", data[1:3])[0]
                width = struct.unpack(">H", data[3:5])[0]
                return (width, height) if width and height else None
            handle.seek(length - 2, 1)


def _png_dimensions(path: Path) -> tuple[int, int] | None:
    with path.open("rb") as handle:
        if handle.read(8) != b"\x89PNG\r\n\x1a\n":
            return None
        chunk = handle.read(8)
        if len(chunk) < 8 or chunk[4:8] != b"IHDR":
            return None
        data = handle.read(8)
        if len(data) < 8:
            return None
        width, height = struct.unpack(">II", data)
        return (width, height) if width and height else None


def _webp_dimensions(path: Path) -> tuple[int, int] | None:
    data = path.read_bytes()
    if len(data) < 30 or data[:4] != b"RIFF" or data[8:12] != b"WEBP":
        return None
    fourcc = data[12:16]
    if fourcc == b"VP8X" and len(data) >= 30:
        width = 1 + int.from_bytes(data[24:27], "little")
        height = 1 + int.from_bytes(data[27:30], "little")
        return width, height
    if fourcc == b"VP8 " and len(data) >= 30:
        start = 20
        if data[start : start + 3] != b"\x9d\x01\x2a":
            return None
        width = int.from_bytes(data[start + 3 : start + 5], "little") & 0x3FFF
        height = int.from_bytes(data[start + 5 : start + 7], "little") & 0x3FFF
        return (width, height) if width and height else None
    if fourcc == b"VP8L" and len(data) >= 25:
        bits = int.from_bytes(data[21:25], "little")
        width = (bits & 0x3FFF) + 1
        height = ((bits >> 14) & 0x3FFF) + 1
        return width, height
    return None


def _gif_dimensions(path: Path) -> tuple[int, int] | None:
    with path.open("rb") as handle:
        data = handle.read(10)
    if len(data) < 10 or data[:6] not in (b"GIF87a", b"GIF89a"):
        return None
    width, height = struct.unpack("<HH", data[6:10])
    return (width, height) if width and height else None
