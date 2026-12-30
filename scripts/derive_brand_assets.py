"""Copy the three approved VECTORA brand assets into the frontend (byte-identical)
and generate non-destructive technical derivatives.

Rules (per the owner's brief and A06):
  * Originals are preserved byte-for-byte under their original filenames.
  * Derivatives only resize/re-encode; nothing is cropped, stretched, recoloured
    or recomposed.
  * A manifest with SHA-256 fingerprints is written for the evidence bundle.

Usage: python scripts/derive_brand_assets.py <source_dir_with_original_pngs>
"""
import hashlib
import json
import shutil
import sys
from pathlib import Path

from PIL import Image

ROOT = Path(__file__).resolve().parents[1]
PUBLIC = ROOT / "frontend" / "public" / "brand"
ORIGINALS = PUBLIC / "originals"
MANIFEST = ROOT / "data" / "docs" / "brand_asset_manifest.json"

# role -> (original filename, derivative basename, target widths, preserve alpha)
ASSETS = {
    "square": ("Vectora_logo-1;1.png", "vectora-square", (512, 192, 180, 32), False),
    "banner": ("Vectora_banner-16;9.png", "vectora-banner", (1600,), False),
    "transparent": (
        "transparent_background_logo_the_same_vectoratm.png",
        "vectora-wordmark",
        (900,),
        True,
    ),
}


def sha256(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def main(src_dir: str) -> None:
    src = Path(src_dir)
    ORIGINALS.mkdir(parents=True, exist_ok=True)
    manifest = {"project": "VECTORA", "assets": [], "derivatives": []}
    for role, (name, base, widths, alpha) in ASSETS.items():
        s = src / name
        if not s.exists():
            sys.exit(f"missing original: {s}")
        dst = ORIGINALS / name
        shutil.copyfile(s, dst)
        digest_src, digest_dst = sha256(s), sha256(dst)
        if digest_src != digest_dst:
            sys.exit(f"copy mismatch for {name}")
        with Image.open(dst) as im:
            im.load()
            manifest["assets"].append(
                {
                    "role": role,
                    "original_file": f"frontend/public/brand/originals/{name}",
                    "sha256": digest_dst,
                    "dimensions": list(im.size),
                    "mode": im.mode,
                    "aspect_ratio": round(im.size[0] / im.size[1], 4),
                }
            )
            for w in widths:
                h = round(im.size[1] * w / im.size[0])
                resized = im.resize((w, h), Image.LANCZOS)
                out = PUBLIC / f"{base}-{w}.png"
                if resized.mode == "RGBA" and not alpha:
                    resized = resized.convert("RGB")
                resized.save(out, optimize=True)
                manifest["derivatives"].append(
                    {
                        "from_role": role,
                        "file": f"frontend/public/brand/{base}-{w}.png",
                        "dimensions": [w, h],
                        "operation": "aspect-preserving LANCZOS resize; no crop/recolor",
                        "sha256": sha256(out),
                    }
                )
    MANIFEST.parent.mkdir(parents=True, exist_ok=True)
    MANIFEST.write_text(json.dumps(manifest, indent=2) + "\n")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main(sys.argv[1])
