#!/usr/bin/env python3
"""Validate the shipped entry.png strictly, then copy it to /output/entry.png.

Gate (named constants below): a real PNG, at most 1024x1024, at most 1 MiB.
Validation walks every PNG chunk and checks each chunk's CRC, requires an
IHDR first, at least one IDAT, and an IEND as the very last chunk with no
trailing bytes -- so a renamed JPEG, a truncated file, or a PNG with junk
appended after IEND all fail loudly instead of being shipped.
"""
import binascii
import hashlib
import shutil
import struct
import sys
from pathlib import Path

PNG_SIGNATURE = b"\x89PNG\r\n\x1a\n"
MAX_WIDTH = 1024
MAX_HEIGHT = 1024
MAX_BYTES = 1024 * 1024  # 1 MiB
IHDR_DATA_LENGTH = 13
VALID_BIT_DEPTHS = {1, 2, 4, 8, 16}
VALID_COLOR_TYPES = {0, 2, 3, 4, 6}  # grey, RGB, palette, grey+alpha, RGBA


def fail(message: str) -> None:
    raise SystemExit(f"FAIL: {message}")


def validate_png(data: bytes) -> tuple[int, int]:
    """Return (width, height) if data is a structurally sound PNG, else fail."""
    if len(data) < len(PNG_SIGNATURE):
        fail(f"entry.png is only {len(data)} bytes -- too small to be a PNG")
    if data[: len(PNG_SIGNATURE)] != PNG_SIGNATURE:
        fail("entry.png does not start with the PNG signature -- not a PNG file")

    offset = len(PNG_SIGNATURE)
    width = height = None
    seen_idat = False
    seen_iend = False
    chunk_index = 0

    while offset < len(data):
        # Each chunk: 4-byte length, 4-byte type, data, 4-byte CRC.
        if offset + 8 > len(data):
            fail(f"truncated PNG: chunk header at byte {offset} runs past end of file")
        (length,) = struct.unpack(">I", data[offset : offset + 4])
        chunk_type = data[offset + 4 : offset + 8]
        try:
            type_name = chunk_type.decode("ascii")
        except UnicodeDecodeError:
            fail(f"chunk {chunk_index} at byte {offset} has a non-ASCII type")
        data_start = offset + 8
        data_end = data_start + length
        crc_end = data_end + 4
        if crc_end > len(data):
            fail(
                f"truncated PNG: {type_name} chunk at byte {offset} declares "
                f"{length} data bytes but the file ends early"
            )
        chunk_data = data[data_start:data_end]
        (stored_crc,) = struct.unpack(">I", data[data_end:crc_end])
        actual_crc = binascii.crc32(chunk_type + chunk_data) & 0xFFFFFFFF
        if actual_crc != stored_crc:
            fail(
                f"corrupt PNG: {type_name} chunk at byte {offset} fails its CRC "
                f"check (stored {stored_crc:#010x}, computed {actual_crc:#010x})"
            )

        if chunk_index == 0 and chunk_type != b"IHDR":
            fail(f"first PNG chunk must be IHDR, found {type_name}")
        if chunk_type == b"IHDR":
            if chunk_index != 0:
                fail("PNG has a second IHDR chunk -- only one header is allowed")
            if length != IHDR_DATA_LENGTH:
                fail(f"IHDR must be {IHDR_DATA_LENGTH} bytes, found {length}")
            width, height = struct.unpack(">II", chunk_data[0:8])
            bit_depth, color_type = chunk_data[8], chunk_data[9]
            if width == 0 or height == 0:
                fail(f"IHDR declares impossible dimensions {width}x{height}")
            if bit_depth not in VALID_BIT_DEPTHS:
                fail(f"IHDR bit depth {bit_depth} is not a valid PNG bit depth")
            if color_type not in VALID_COLOR_TYPES:
                fail(f"IHDR color type {color_type} is not a valid PNG color type")
            compression, filter_method, interlace = chunk_data[10], chunk_data[11], chunk_data[12]
            if compression != 0:
                fail(f"IHDR compression method {compression} is undefined (only 0 exists)")
            if filter_method != 0:
                fail(f"IHDR filter method {filter_method} is undefined (only 0 exists)")
            if interlace not in (0, 1):
                fail(f"IHDR interlace method {interlace} is invalid (0 or 1 only)")
        elif chunk_type == b"IDAT":
            seen_idat = True
        elif chunk_type == b"IEND":
            if length != 0:
                fail(f"IEND must be empty, found {length} data bytes")
            seen_iend = True
            if crc_end != len(data):
                fail(
                    f"{len(data) - crc_end} trailing byte(s) after IEND -- "
                    "refusing to ship a PNG with appended data"
                )
        offset = crc_end
        chunk_index += 1

    if width is None or height is None:
        fail("PNG has no IHDR chunk")
    if not seen_idat:
        fail("PNG has no IDAT chunk -- it carries no image data")
    if not seen_iend:
        fail("PNG has no IEND chunk -- the file is truncated")
    return width, height


def main() -> None:
    src = Path(__file__).resolve().parent / "entry.png"
    if not src.is_file():
        fail(f"shipped image not found: {src}")
    data = src.read_bytes()
    if len(data) == 0:
        fail("entry.png is empty (0 bytes)")
    if len(data) > MAX_BYTES:
        fail(f"entry.png is {len(data)} bytes, over the {MAX_BYTES}-byte (1 MiB) gate")
    width, height = validate_png(data)
    if width > MAX_WIDTH or height > MAX_HEIGHT:
        fail(
            f"entry.png is {width}x{height}, over the "
            f"{MAX_WIDTH}x{MAX_HEIGHT} dimension gate"
        )

    source_digest = hashlib.sha256(data).hexdigest()
    for dest_dir in (Path("/output"), Path.cwd() / "output"):
        try:
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest = dest_dir / "entry.png"
            shutil.copyfile(src, dest)
            written = dest.read_bytes()
            if hashlib.sha256(written).hexdigest() != source_digest:
                fail(f"copy verification failed: {dest} differs from {src}")
            print(f"OK: wrote {dest} ({width}x{height}, {len(data)} bytes)")
            return
        except OSError as e:
            print(f"warn: cannot write {dest_dir}: {e}", file=sys.stderr)
    fail("could not write /output/entry.png or ./output/entry.png")


if __name__ == "__main__":
    main()
