from pathlib import Path
from PIL import Image, ImageDraw
import json
import tempfile
import zipfile

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "MAU_Spezialpapier_CMD_1001_1.21.11.zip"
ARROW_DIR = "custom/maumod/mausmp/pet_arrows"
MODEL_PREFIX = "minecraft:custom/maumod/mausmp/pet_arrows"


def make_arrow(direction: str, dest: Path):
    img = Image.new("RGBA", (32, 32), (0, 0, 0, 0))
    draw = ImageDraw.Draw(img)

    # Draw one blue arrow; the left arrow is a mirrored version of the right.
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


def write_json(path: Path, data):
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    with zipfile.ZipFile(PACK, "r") as zin:
        bad = zin.testzip()
        if bad:
            raise RuntimeError(f"Original ZIP failed CRC at {bad}")
        zin.extractall(work)

    assets = work / "assets" / "minecraft"
    items_dir = assets / "items"
    models_dir = assets / "models" / "custom" / "maumod" / "mausmp" / "pet_arrows"
    textures_dir = assets / "textures" / "custom" / "maumod" / "mausmp" / "pet_arrows"
    atlas_path = assets / "atlases" / "items.json"

    # Save the two pre-existing item definitions and verify they remain byte-for-byte unchanged.
    protected_items = {}
    for rel in ("items/chest.json", "items/paper.json"):
        path = assets / rel
        if path.exists():
            protected_items[rel] = path.read_bytes()

    # Remove only arrow files from earlier attempts; no existing crate/Eistab files are touched.
    for old in (
        assets / "items" / "mausmp_pet_arrow_left.json",
        assets / "items" / "mausmp_pet_arrow_right.json",
        assets / "models" / "item" / "mausmp_pet_arrow_left.json",
        assets / "models" / "item" / "mausmp_pet_arrow_right.json",
        assets / "textures" / "item" / "mausmp_pet_arrow_left.png",
        assets / "textures" / "item" / "mausmp_pet_arrow_right.png",
        assets / "items" / "pet_arrow_left.json",
        assets / "items" / "pet_arrow_right.json",
        assets / "models" / "item" / "pet_arrow_left.json",
        assets / "models" / "item" / "pet_arrow_right.json",
        assets / "textures" / "item" / "pet_arrow_left.png",
        assets / "textures" / "item" / "pet_arrow_right.png",
    ):
        old.unlink(missing_ok=True)

    # Item definition follows the exact pattern used by chest.json:
    # range_dispatch -> minecraft:model -> assets/minecraft/models/custom/...
    glass_item_path = items_dir / "glass_pane.json"
    if glass_item_path.exists():
        glass_item = json.loads(glass_item_path.read_text(encoding="utf-8"))
        dispatch = glass_item.get("model", {})
        if dispatch.get("type") != "minecraft:range_dispatch" or dispatch.get("property") != "minecraft:custom_model_data":
            old_model = dispatch
            glass_item = {
                "model": {
                    "type": "minecraft:range_dispatch",
                    "property": "minecraft:custom_model_data",
                    "entries": [],
                    "fallback": old_model
                }
            }
            dispatch = glass_item["model"]
    else:
        glass_item = {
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
        dispatch = glass_item["model"]

    entries = dispatch.setdefault("entries", [])
    arrow_models = {
        2002: f"{MODEL_PREFIX}/left",
        2003: f"{MODEL_PREFIX}/right",
    }
    for threshold, model_id in arrow_models.items():
        matches = [e for e in entries if float(e.get("threshold", -1)) == threshold]
        if matches:
            for entry in matches:
                entry["model"] = {"type": "minecraft:model", "model": model_id}
        else:
            entries.append({
                "threshold": threshold,
                "model": {"type": "minecraft:model", "model": model_id}
            })
    entries.sort(key=lambda e: float(e["threshold"]))
    write_json(glass_item_path, glass_item)

    # Models and textures use the same custom/maumod/... folder convention as Weihnachtskiste.
    for direction in ("left", "right"):
        make_arrow(direction, textures_dir / f"{direction}.png")
        model = {
            "parent": "minecraft:item/generated",
            "textures": {
                "layer0": f"{MODEL_PREFIX}/{direction}"
            }
        }
        write_json(models_dir / f"{direction}.json", model)

    # Register the whole arrow texture folder using the same atlas directory source
    # pattern already used for maublitztruhe and weihnachtskiste.
    atlas = json.loads(atlas_path.read_text(encoding="utf-8")) if atlas_path.exists() else {"sources": []}
    sources = atlas.setdefault("sources", [])
    sources[:] = [
        source for source in sources
        if not (
            (source.get("type") == "minecraft:directory" and source.get("source") == ARROW_DIR)
            or (
                source.get("type") == "minecraft:single"
                and source.get("resource") in (
                    "minecraft:item/mausmp_pet_arrow_left",
                    "minecraft:item/mausmp_pet_arrow_right",
                    "minecraft:item/pet_arrow_left",
                    "minecraft:item/pet_arrow_right",
                )
            )
        )
    ]
    sources.append({
        "type": "minecraft:directory",
        "source": ARROW_DIR,
        "prefix": f"{ARROW_DIR}/"
    })
    write_json(atlas_path, atlas)

    # Prove the existing chest/Eistab item definitions were not changed.
    for rel, original_bytes in protected_items.items():
        assert (assets / rel).read_bytes() == original_bytes, f"Existing item changed: {rel}"

    updated_zip = PACK.with_suffix(".updated.zip")
    with zipfile.ZipFile(updated_zip, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=9) as zout:
        for path in sorted(work.rglob("*")):
            if path.is_file():
                zout.write(path, path.relative_to(work).as_posix())

    with zipfile.ZipFile(updated_zip, "r") as check:
        bad = check.testzip()
        if bad:
            raise RuntimeError(f"Updated ZIP failed CRC at {bad}")
        names = set(check.namelist())
        assert "assets/minecraft/items/glass_pane.json" in names
        for direction in ("left", "right"):
            assert f"assets/minecraft/models/custom/maumod/mausmp/pet_arrows/{direction}.json" in names
            assert f"assets/minecraft/textures/custom/maumod/mausmp/pet_arrows/{direction}.png" in names
        final_glass = json.loads(check.read("assets/minecraft/items/glass_pane.json"))
        for threshold, model_id in arrow_models.items():
            assert any(
                float(e.get("threshold", -1)) == threshold
                and e.get("model", {}).get("model") == model_id
                for e in final_glass["model"]["entries"]
            )
        final_atlas = json.loads(check.read("assets/minecraft/atlases/items.json"))
        assert any(
            s.get("type") == "minecraft:directory"
            and s.get("source") == ARROW_DIR
            and s.get("prefix") == f"{ARROW_DIR}/"
            for s in final_atlas["sources"]
        )
        for rel, original_bytes in protected_items.items():
            assert check.read(f"assets/minecraft/{rel}") == original_bytes

    updated_zip.replace(PACK)

print(f"Built {PACK.name}: Glass Pane CMD 2002/2003 using the same custom model/texture folder convention as Weihnachtskiste. Existing chest.json and paper.json were preserved unchanged.")
