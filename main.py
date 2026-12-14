#!/usr/bin/env python3
"""Copy shipped entry.png to /output/entry.png, validating gate: PNG, <=1024x1024, <=1 MiB."""
import shutil, struct, sys
from pathlib import Path

def png_dims(data: bytes):
    if data[:8] != b"\x89PNG\r\n\x1a\n":
        raise SystemExit("FAIL: entry.png is not a PNG")
    if data[12:16] != b"IHDR":
        raise SystemExit("FAIL: PNG missing IHDR")
    w, h = struct.unpack(">II", data[16:24])
    return w, h

def main():
    src = Path(__file__).resolve().parent / "entry.png"
    if not src.is_file():
        raise SystemExit(f"FAIL: shipped image not found: {src}")
    data = src.read_bytes()
    if len(data) > 1024 * 1024:
        raise SystemExit(f"FAIL: entry.png {len(data)} bytes > 1 MiB gate")
    w, h = png_dims(data)
    if w > 1024 or h > 1024:
        raise SystemExit(f"FAIL: entry.png {w}x{h} exceeds 1024x1024 gate")
    for dest_dir in (Path("/output"), Path.cwd() / "output"):
        try:
            dest_dir.mkdir(parents=True, exist_ok=True)
            dest = dest_dir / "entry.png"
            shutil.copyfile(src, dest)
            print(f"OK: wrote {dest} ({w}x{h}, {len(data)} bytes)")
            return
        except OSError as e:
            print(f"warn: cannot write {dest_dir}: {e}", file=sys.stderr)
    raise SystemExit("FAIL: could not write /output/entry.png or ./output/entry.png")

if __name__ == "__main__":
    main()
