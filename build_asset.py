from __future__ import annotations
import base64
from pathlib import Path

def main():
    root = Path(__file__).resolve().parent
    chunks = sorted((root / "assets" / "landscape_b64").glob("part_*.txt"))
    if not chunks:
        raise SystemExit("Missing encoded 8K landscape chunks")
    payload = "".join(p.read_text(encoding="ascii").strip() for p in chunks)
    out = root / "wallpapers" / "landscape_8k.webp"
    out.parent.mkdir(parents=True, exist_ok=True)
    out.write_bytes(base64.b64decode(payload, validate=True))
    print(f"Restored {out} from {len(chunks)} parts ({out.stat().st_size:,} bytes)")

if __name__ == "__main__":
    main()