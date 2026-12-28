"""One-time sparse downloader for lightweight KayKit CC0 1.0 .glb + .png assets."""
from __future__ import annotations

import json
import shutil
import subprocess
import tempfile
from pathlib import Path

BASE_DIR = Path(__file__).resolve().parent.parent
OUT_DIR = BASE_DIR / "static" / "assets" / "kaykit"

REPOS = {
    "adventures": "https://github.com/KayKit-Game-Assets/KayKit-Character-Pack-Adventures-1.0.git",
    "skeletons": "https://github.com/KayKit-Game-Assets/KayKit-Character-Pack-Skeletons-1.0.git",
    "dungeon": "https://github.com/KayKit-Game-Assets/KayKit-Dungeon-Remastered-1.0.git",
}

TARGETS = {
    "adventures": {
        "characters": [
            "Knight.glb",
            "Mage.glb",
            "Rogue_Hooded.glb",
            "Barbarian.glb",
        ],
        "weapons": [
            "sword_1handed.glb",
            "shield_round.glb",
            "staff.glb",
            "dagger.glb",
            "axe_2handed.glb",
            "bow.glb",
        ],
        "textures": [
            "knight_texture.png",
            "mage_texture.png",
            "rogue_texture.png",
            "barbarian_texture.png",
        ],
    },
    "skeletons": {
        "characters": [
            "Skeleton_Warrior.glb",
            "Skeleton_Mage.glb",
            "Skeleton_Rogue.glb",
            "Skeleton_Minion.glb",
        ],
        "textures": [
            "skeleton_texture.png",
        ],
    },
    "dungeon": {
        "dungeon": [
            "floor_tile_large.glb",
            "pillar_decorated.glb",
            "torch_mounted.glb",
            "banner_red.glb",
            "wall_arched.glb",
            "rubble_half.glb",
        ],
        "textures": [
            "dungeon_texture.png",
        ],
    },
}


def find_file(root: Path, filename: str) -> Path | None:
    stem = Path(filename).stem
    candidates = [filename, f"{stem}.gltf.glb"]
    for cand in candidates:
        exact = list(root.rglob(cand))
        if exact:
            exact.sort(key=lambda p: (0 if "gltf" in str(p).lower() else 1, len(str(p))))
            return exact[0]
    lower_cands = {c.lower() for c in candidates}
    for p in root.rglob("*"):
        if p.is_file() and p.name.lower() in lower_cands:
            return p
    return None


def main() -> None:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for sub in ("characters", "weapons", "dungeon", "textures"):
        (OUT_DIR / sub).mkdir(parents=True, exist_ok=True)

    manifest: dict[str, dict] = {"files": {}, "total_bytes": 0}

    with tempfile.TemporaryDirectory(prefix="kaykit_") as tmp:
        tmp_path = Path(tmp)
        for key, url in REPOS.items():
            repo_dir = tmp_path / key
            print(f"Cloning {key} (shallow)...")
            subprocess.run(
                ["git", "clone", "--depth", "1", url, str(repo_dir)],
                check=True,
            )
            for subdir, filenames in TARGETS[key].items():
                for fname in filenames:
                    src = find_file(repo_dir, fname)
                    if not src:
                        print(f"  [WARN] Missing {fname} in {key}")
                        continue
                    dst = OUT_DIR / subdir / fname
                    shutil.copy2(src, dst)
                    sz = dst.stat().st_size
                    rel = f"/static/assets/kaykit/{subdir}/{fname}"
                    manifest["files"][f"{subdir}/{fname}"] = {"url": rel, "bytes": sz}
                    manifest["total_bytes"] += sz
                    print(f"  [OK] {rel} ({sz / 1024:.1f} KB)")

    manifest_path = OUT_DIR / "manifest.json"
    manifest_path.write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    mb = manifest["total_bytes"] / (1024 * 1024)
    print(f"\nDone! Total KayKit footprint: {mb:.2f} MB ({len(manifest['files'])} files).")


if __name__ == "__main__":
    main()
