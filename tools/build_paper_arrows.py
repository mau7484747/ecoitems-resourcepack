from pathlib import Path
from PIL import Image, ImageDraw
import json
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "MAU_Spezialpapier_CMD_1001_1.21.11.zip"
NAMESPACE = "mausmp"


def make_arrow(direction: str, dest: Path):
    img = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    right = [(3, 11), (18, 11), (18, 5), (30, 16), (18, 27), (18, 21), (3, 21)]
    points = right if direction == "right" else [(31 - x, y) for x, y in right]
    draw.polygon([(x, y + 2) for x, y in points], fill=(0, 12, 35, 155))
    draw.polygon(points, fill=(5, 43, 105, 255))

    inner_right = [(5, 13), (19, 13), (19, 9), (27, 16), (19, 23), (19, 19), (5, 19)]
    inner = inner_right if direction == "right" else [(31 - x, y) for x, y in inner_right]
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

    mc_assets = work / "assets" / "minecraft"
    atlas_path = mc_assets / "atlases" / "items.json"
    atlas_path.parent.mkdir(parents=True, exist_ok=True)

    # The arrows get their own namespaced item models. This avoids replacing
    # minecraft:glass_pane's global item definition, which may be supplied by
    # another resource pack in the proxy's pack stack.
    ns_assets = work / "assets" / NAMESPACE
    items_dir = ns_assets / "items"
    models_dir = ns_assets / "models" / "item"
    textures_dir = ns_assets / "textures" / "item"
    for folder in (items_dir, models_dir, textures_dir):
        folder.mkdir(parents=True, exist_ok=True)

    # Remove the old global Glass Pane override and old minecraft-namespace
    # arrow resources so the pack no longer changes ordinary glass panes.
    (mc_assets / "items" / "glass_pane.json").unlink(missing_ok=True)
    for old in (
        mc_assets / "models" / "item" / "pet_arrow_left.json",
        mc_assets / "models" / "item" / "pet_arrow_right.json",
        mc_assets / "textures" / "item" / "pet_arrow_left.png",
        mc_assets / "textures" / "item" / "pet_arrow_right.png",
    ):
        old.unlink(missing_ok=True)

    # Eistab stays on PAPER CMD 1001. Do not add any arrow mapping to paper.
    paper_path = mc_assets / "items" / "paper.json"
    paper = json.loads(paper_path.read_text(encoding="utf-8"))
    paper_model = paper.get("model", {})
    if paper_model.get("type") == "minecraft:range_dispatch":
        paper_model["entries"] = [
            entry for entry in paper_model.get("entries", [])
            if not (
                int(float(entry.get("threshold", -1))) in (1002, 1003, 2002, 2003)
                and "arrow" in entry.get("model", {}).get("model", "")
            )
        ]
    paper_path.write_text(json.dumps(paper, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    for direction, cmd in (("left", 2002), ("right", 2003)):
        make_arrow(direction, textures_dir / f"pet_arrow_{direction}.png")

        item_definition = {
            "model": {
                "type": "minecraft:model",
                "model": f"{NAMESPACE}:item/pet_arrow_{direction}"
            }
        }
        (items_dir / f"pet_arrow_{direction}.json").write_text(
            json.dumps(item_definition, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8"
        )

        model = {
            "parent": "minecraft:item/generated",
            "textures": {"layer0": f"{NAMESPACE}:item/pet_arrow_{direction}"}
        }
        (models_dir / f"pet_arrow_{direction}.json").write_text(
            json.dumps(model, ensure_ascii=False, indent=2) + "\n",
            encoding="utf-8"
        )

    atlas = json.loads(atlas_path.read_text(encoding="utf-8")) if atlas_path.exists() else {"sources": []}
    sources = atlas.setdefault("sources", [])
    sources[:] = [
        source for source in sources
        if not (
            source.get("type") == "minecraft:single"
            and source.get("resource") in (
                "minecraft:item/pet_arrow_left",
                "minecraft:item/pet_arrow_right",
                f"{NAMESPACE}:item/pet_arrow_left",
                f"{NAMESPACE}:item/pet_arrow_right",
            )
        )
    ]
    for direction in ("left", "right"):
        sources.append({
            "type": "minecraft:single",
            "resource": f"{NAMESPACE}:item/pet_arrow_{direction}"
        })
    atlas_path.write_text(json.dumps(atlas, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

    updated_zip = PACK.with_suffix(".updated.zip")
    with zipfile.ZipFile(updated_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zout:
        for path in sorted(work.rglob("*")):
            if path.is_file():
                zout.write(path, path.relative_to(work).as_posix())

    with zipfile.ZipFile(updated_zip, "r") as check:
        bad = check.testzip()
        if bad:
            raise RuntimeError(f"Updated ZIP failed CRC at {bad}")
        assert "assets/minecraft/items/glass_pane.json" not in check.namelist()
        assert "assets/mausmp/items/pet_arrow_left.json" in check.namelist()
        assert "assets/mausmp/items/pet_arrow_right.json" in check.namelist()
        assert "assets/mausmp/models/item/pet_arrow_left.json" in check.namelist()
        assert "assets/mausmp/models/item/pet_arrow_right.json" in check.namelist()
        assert "assets/mausmp/textures/item/pet_arrow_left.png" in check.namelist()
        assert "assets/mausmp/textures/item/pet_arrow_right.png" in check.namelist()

        final_paper = json.loads(check.read("assets/minecraft/items/paper.json"))
        assert any(
            float(entry.get("threshold", -1)) == 1001
            and entry.get("model", {}).get("model") == "minecraft:item/netherite_sword_mau_eisstab"
            for entry in final_paper.get("model", {}).get("entries", [])
        )

    updated_zip.replace(PACK)

print(f"Updated {PACK.name}: namespaced item models {NAMESPACE}:pet_arrow_left/right. PAPER CMD 1001 remains the Eistab.")
