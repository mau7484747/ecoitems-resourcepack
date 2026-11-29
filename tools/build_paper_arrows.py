from pathlib import Path
from PIL import Image, ImageDraw
import json
import shutil
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "MAU_Spezialpapier_CMD_1001_1.21.11.zip"

def make_arrow(direction: str, dest: Path):
    img = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    right = [(3, 11), (18, 11), (18, 5), (30, 16), (18, 27), (18, 21), (3, 21)]
    points = right if direction == "right" else [(31 - x, y) for x, y in right]
    draw.polygon([(x, y + 2) for x, y in points], fill=(0, 12, 35, 155))
    draw.polygon(points, fill=(5, 43, 105, 255))

    base_inner = [(5, 13), (19, 13), (19, 9), (27, 16), (19, 23), (19, 19), (5, 19)]
    inner = base_inner if direction == "right" else [(31 - x, y) for x, y in base_inner]
    draw.polygon(inner, fill=(24, 155, 255, 255))

    if direction == "right":
        draw.line([(6, 13), (18, 13), (18, 11)], fill=(153, 235, 255, 255), width=1)
        draw.line([(7, 15), (16, 15)], fill=(91, 205, 255, 255), width=1)
        draw.point((22, 14), fill=(190, 246, 255, 255))
        draw.point((27, 16), fill=(220, 250, 255, 255))
    else:
        draw.line([(26, 13), (14, 13), (14, 11)], fill=(153, 235, 255, 255), width=1)
        draw.line([(25, 15), (16, 15)], fill=(91, 205, 255, 255), width=1)
        draw.point((10, 14), fill=(190, 246, 255, 255))
        draw.point((4, 16), fill=(220, 250, 255, 255))

    dest.parent.mkdir(parents=True, exist_ok=True)
    img.save(dest, optimize=True)

with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    with zipfile.ZipFile(PACK, "r") as zin:
        bad = zin.testzip()
        if bad:
            raise RuntimeError(f"Original ZIP failed CRC at {bad}")
        zin.extractall(work)

    assets = work / "assets" / "minecraft"
    items_dir = assets / "items"
    models_dir = assets / "models" / "item"
    textures_dir = assets / "textures" / "item"
    atlas_path = assets / "atlases" / "items.json"
    for folder in (items_dir, models_dir, textures_dir, atlas_path.parent):
        folder.mkdir(parents=True, exist_ok=True)

    # Textures and models have their own names; they are attached to GLASS_PANE,
    # never to PAPER, so they cannot inherit the Eistab mapping (CMD 1001).
    make_arrow("left", textures_dir / "pet_arrow_left.png")
    make_arrow("right", textures_dir / "pet_arrow_right.png")

    for direction in ("left", "right"):
        model = {
            "parent": "minecraft:item/generated",
            "textures": {"layer0": f"minecraft:item/pet_arrow_{direction}"}
        }
        (models_dir / f"pet_arrow_{direction}.json").write_text(
            json.dumps(model, ensure_ascii=False, indent=2) + "\\n",
            encoding="utf-8"
        )

    # Remove the old arrow dispatch from PAPER, leaving the Eistab CMD 1001 intact.
    paper_path = items_dir / "paper.json"
    paper = json.loads(paper_path.read_text(encoding="utf-8"))
    paper_dispatch = paper.get("model", {})
    if paper_dispatch.get("type") == "minecraft:range_dispatch" and paper_dispatch.get("property") == "minecraft:custom_model_data":
        paper_entries = paper_dispatch.setdefault("entries", [])
        paper_entries[:] = [
            entry for entry in paper_entries
            if not (
                int(float(entry.get("threshold", -1))) in (1002, 1003, 2002, 2003)
                and entry.get("model", {}).get("type") == "minecraft:model"
                and entry.get("model", {}).get("model", "").endswith(("_arrow_left", "_arrow_right"))
            )
        ]
    paper_path.write_text(json.dumps(paper, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")

    # Add a separate item definition for GLASS_PANE. Its fallback remains the
    # vanilla glass-pane item model; only CMD 2002 and 2003 select our flat arrows.
    glass_path = items_dir / "glass_pane.json"
    if glass_path.exists():
        glass = json.loads(glass_path.read_text(encoding="utf-8"))
        glass_dispatch = glass.get("model", {})
        if glass_dispatch.get("type") != "minecraft:range_dispatch" or glass_dispatch.get("property") != "minecraft:custom_model_data":
            glass = {
                "model": {
                    "type": "minecraft:range_dispatch",
                    "property": "minecraft:custom_model_data",
                    "entries": [],
                    "fallback": glass.get("model", {
                        "type": "minecraft:model",
                        "model": "minecraft:item/glass_pane"
                    })
                }
            }
            glass_dispatch = glass["model"]
    else:
        glass = {
            "model": {
                "type": "minecraft:range_dispatch",
                "property": "minecraft:custom_model_data",
                "entries": [],
                "fallback": {
                    "type": "minecraft:model",
                    "model": "minecraft:item/glass_pane"
                }
            }
        }
        glass_dispatch = glass["model"]

    glass_entries = glass_dispatch.setdefault("entries", [])
    new_entries = {
        2002: "minecraft:item/pet_arrow_left",
        2003: "minecraft:item/pet_arrow_right",
    }
    for threshold, model_id in new_entries.items():
        existing = [entry for entry in glass_entries if float(entry.get("threshold", -1)) == float(threshold)]
        if existing and any(entry.get("model", {}).get("model") != model_id for entry in existing):
            raise RuntimeError(f"Glass pane CMD {threshold} already exists with a different model; refusing to overwrite it.")
        if not existing:
            glass_entries.append({
                "threshold": threshold,
                "model": {"type": "minecraft:model", "model": model_id}
            })
    glass_entries.sort(key=lambda entry: float(entry["threshold"]))
    glass_path.write_text(json.dumps(glass, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")

    # Drop obsolete paper-arrow resources so there is only one supported implementation.
    for obsolete in (
        models_dir / "paper_arrow_left.json",
        models_dir / "paper_arrow_right.json",
        textures_dir / "paper_arrow_left.png",
        textures_dir / "paper_arrow_right.png",
    ):
        obsolete.unlink(missing_ok=True)

    atlas = json.loads(atlas_path.read_text(encoding="utf-8")) if atlas_path.exists() else {"sources": []}
    sources = atlas.setdefault("sources", [])
    sources[:] = [
        source for source in sources
        if source.get("type") != "minecraft:single"
        or source.get("resource") not in (
            "minecraft:item/paper_arrow_left",
            "minecraft:item/paper_arrow_right",
        )
    ]
    for direction in ("left", "right"):
        resource = f"minecraft:item/pet_arrow_{direction}"
        if not any(s.get("type") == "minecraft:single" and s.get("resource") == resource for s in sources):
            sources.append({"type": "minecraft:single", "resource": resource})
    atlas_path.write_text(json.dumps(atlas, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    temp_zip = PACK.with_suffix(".updated.zip")
    with zipfile.ZipFile(temp_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zout:
        for path in sorted(work.rglob("*")):
            if path.is_file():
                zout.write(path, path.relative_to(work).as_posix())

    with zipfile.ZipFile(temp_zip, "r") as check:
        bad = check.testzip()
        if bad:
            temp_zip.unlink(missing_ok=True)
            raise RuntimeError(f"Updated ZIP failed CRC at {bad}")
        final_paper = json.loads(check.read("assets/minecraft/items/paper.json"))
        assert any(float(e["threshold"]) == 1001 and e["model"]["model"] == "minecraft:item/netherite_sword_mau_eisstab"
                   for e in final_paper["model"]["entries"])
        assert not any(
            float(e["threshold"]) in (1002, 1003, 2002, 2003)
            and "arrow" in e.get("model", {}).get("model", "")
            for e in final_paper["model"]["entries"]
        )
        final_glass = json.loads(check.read("assets/minecraft/items/glass_pane.json"))
        for threshold, model_id in new_entries.items():
            assert any(
                float(e["threshold"]) == threshold and e["model"]["model"] == model_id
                for e in final_glass["model"]["entries"]
            )
        assert final_glass["model"]["fallback"]["model"] == "minecraft:item/glass_pane"
        assert "assets/minecraft/textures/item/pet_arrow_left.png" in check.namelist()
        assert "assets/minecraft/textures/item/pet_arrow_right.png" in check.namelist()
        assert "assets/minecraft/models/item/pet_arrow_left.json" in check.namelist()
        assert "assets/minecraft/models/item/pet_arrow_right.json" in check.namelist()

    temp_zip.replace(PACK)

print(f"Updated {PACK.name}: GLASS_PANE CMD 2002 (left), CMD 2003 (right); PAPER CMD 1001 remains the Eistab.")
