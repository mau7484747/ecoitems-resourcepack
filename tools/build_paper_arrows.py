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

    make_arrow("left", textures_dir / "paper_arrow_left.png")
    make_arrow("right", textures_dir / "paper_arrow_right.png")

    for direction in ("left", "right"):
        model = {
            "parent": "minecraft:item/generated",
            "textures": {"layer0": f"minecraft:item/paper_arrow_{direction}"}
        }
        (models_dir / f"paper_arrow_{direction}.json").write_text(
            json.dumps(model, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8"
        )

    paper_path = items_dir / "paper.json"
    paper = json.loads(paper_path.read_text(encoding="utf-8"))
    dispatch = paper.get("model", {})
    if dispatch.get("type") != "minecraft:range_dispatch" or dispatch.get("property") != "minecraft:custom_model_data":
        raise RuntimeError("paper.json does not use the expected 1.21.11 custom_model_data range_dispatch.")

    entries = dispatch.setdefault("entries", [])
    # The old 1002/1003 values are deliberately freed; only the Eistab stays at 1001.
    # Remove those entries only when they point to our previous arrow models.
    old_arrow_models = {
        1002: "minecraft:item/paper_arrow_left",
        1003: "minecraft:item/paper_arrow_right",
    }
    for threshold, old_model in old_arrow_models.items():
        entries[:] = [
            entry for entry in entries
            if not (
                float(entry.get("threshold", -1)) == float(threshold)
                and entry.get("model", {}).get("model") == old_model
            )
        ]

    new_entries = {
        2002: "minecraft:item/paper_arrow_left",
        2003: "minecraft:item/paper_arrow_right",
    }
    for threshold, model_id in new_entries.items():
        existing = [e for e in entries if float(e.get("threshold", -1)) == float(threshold)]
        if existing and any(e.get("model", {}).get("model") != model_id for e in existing):
            raise RuntimeError(f"CMD {threshold} already exists with a different model; refusing to overwrite it.")
        if not existing:
            entries.append({
                "threshold": threshold,
                "model": {"type": "minecraft:model", "model": model_id}
            })
    entries.sort(key=lambda e: float(e["threshold"]))
    paper_path.write_text(json.dumps(paper, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    atlas = json.loads(atlas_path.read_text(encoding="utf-8")) if atlas_path.exists() else {"sources": []}
    sources = atlas.setdefault("sources", [])
    for direction in ("left", "right"):
        resource = f"minecraft:item/paper_arrow_{direction}"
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
        for threshold, model_id in new_entries.items():
            assert any(
                float(e["threshold"]) == threshold and e["model"]["model"] == model_id
                for e in final_paper["model"]["entries"]
            )
        for threshold in (1002, 1003):
            assert not any(
                float(e["threshold"]) == threshold
                and e.get("model", {}).get("model", "").startswith("minecraft:item/paper_arrow_")
                for e in final_paper["model"]["entries"]
            )
        assert "assets/minecraft/textures/item/paper_arrow_left.png" in check.namelist()
        assert "assets/minecraft/textures/item/paper_arrow_right.png" in check.namelist()

    temp_zip.replace(PACK)

print(f"Updated {PACK.name} with paper CMD 2002 (left) and 2003 (right); CMD 1001 remains the Eistab.")
