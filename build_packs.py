#!/usr/bin/env python3
import io
import json
import os
from pathlib import Path
from PIL import Image

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"

rig_manifest = json.loads((ASSETS / "animal_rig_manifest.json").read_text("utf-8"))
animal_kinds = ["horse", "cow", "sheep", "chicken", "goose", "pigeon", "wild_goose"]
rig_names = [f"{k}_rig_{p}" for k, d in rig_manifest.items() for p in d["parts"]]
autumn_tree_names = [f"autumn_trees_p0_{i:02d}" for i in range(1, 7)]
grove_peach_names = [f"spring_peach_forest_{i:02d}" for i in range(1, 7)]
grove_sakura_names = [f"spring_celestial_sakura_{i:02d}" for i in range(1, 7)]
spring_tree_names = ["spring_trees_p1_02", "spring_trees_p1_04", "spring_trees_p1_05"]
spring_flower_names = [f"spring_flowers_p1_{i:02d}" for i in range(1, 7)] + [
    f"spring_flowers_p2_{i:02d}" for i in range(1, 7)
]
harvest_names = [f"autumn_harvest_props_{i:02d}" for i in range(1, 7)]
farmer_counts = [("wheat", 3), ("corn", 4), ("pitchfork", 3)]
farmer_names = [f"farmer_{k}_anim_{i:02d}" for k, c in farmer_counts for i in range(1, c + 1)]
summer_cottage_names = [f"summer_cottage_{i:02d}" for i in range(1, 9)]
autumn_rabbit_names = [f"autumn_rabbits_{i:02d}" for i in range(1, 6)]
farmstead_names = [f"farmstead_{i:02d}" for i in range(1, 9)]
winter_carriage_names = ["winter_carriage_front", "winter_carriage_side", "winter_carriage_back"]
summer_mushroom_names = [f"summer_mushroom_{i:02d}" for i in range(1, 5)]
horse_variant_names = [
    "horse_black_anim_01", "horse_black_anim_02", "horse_black_anim_03",
    "horse_white_anim_01", "horse_white_anim_02", "horse_white_anim_03",
]

all_names = (
    [
        "ground_dual", "sky_panorama", "sky_autumn_panorama", "sky_spring_panorama",
        "summer_buildings_01", "summer_buildings_02", "summer_buildings_03", "summer_buildings_04",
        "summer_buildings_01_glow", "summer_buildings_02_glow", "summer_buildings_03_glow",
        "winter_buildings_01", "winter_buildings_02", "winter_buildings_03",
        "winter_buildings_04", "winter_buildings_05", "winter_buildings_06",
        "winter_buildings_01_glow", "winter_buildings_02_glow", "winter_buildings_05_glow",
    ]
    + [f"summer_props_{i:02d}" for i in range(1, 11)]
    + [f"winter_props_{i:02d}" for i in range(1, 8)]
    + [f"explore_growth_{i:02d}" for i in range(1, 7)]
    + [f"player_girl_{i:02d}" for i in range(1, 7)]
    + [f"butterfly_{i:02d}" for i in range(1, 11)]
    + [f"{k}_anim_{i:02d}" for k in animal_kinds for i in (1, 2, 3)]
    + horse_variant_names
    + rig_names
    + autumn_tree_names
    + spring_tree_names
    + ["spring_trees_p1_01", "spring_trees_p1_03", "spring_trees_p1_06"]
    + grove_peach_names
    + grove_sakura_names
    + spring_flower_names
    + summer_cottage_names
    + ["summer_cottage_01_glow", "spring_manor_01", "spring_manor_01_glow"]
    + autumn_rabbit_names
    + farmstead_names
    + winter_carriage_names
    + summer_mushroom_names
    + harvest_names
    + farmer_names
)
assert len(all_names) == 197, f"Expected 197 names, got {len(all_names)}"

core_set = set(
    ["ground_dual", "sky_autumn_panorama", "summer_props_10", "spring_trees_p1_03"]
    + [f"player_girl_{i:02d}" for i in range(1, 7)]
    + autumn_tree_names
    + farmstead_names
    + harvest_names
    + farmer_names
    + autumn_rabbit_names
    + [f"butterfly_{i:02d}" for i in range(1, 11)]
    + [f"pigeon_anim_{i:02d}" for i in (1, 2, 3)]
    + [f"wild_goose_anim_{i:02d}" for i in (1, 2, 3)]
)

need_alpha_box = set(
    [f"{k}_anim_{i:02d}" for k in animal_kinds for i in (1, 2, 3)]
    + horse_variant_names
    + farmer_names
    + [
        "summer_props_10", "summer_cottage_04", "winter_props_01",
        "spring_trees_p1_01", "spring_trees_p1_03", "spring_trees_p1_06",
    ]
    + autumn_tree_names
    + spring_tree_names
    + grove_peach_names
    + grove_sakura_names
)

pack_blobs = {"core": bytearray(), "rest_0": bytearray(), "rest_1": bytearray()}
files_meta = {}
bounds_meta = {}
rest_toggle = 0

for name in all_names:
    png_path = ASSETS / f"{name}.png"
    png_bytes = png_path.read_bytes()
    src_im = Image.open(io.BytesIO(png_bytes))
    w, h = src_im.size

    if name == "ground_dual":
        chosen_bytes = png_bytes
        mime = "image/png"
    else:
        has_alpha = ("A" in src_im.mode) or ("transparency" in src_im.info)
        conv = src_im.convert("RGBA" if has_alpha else "RGB")
        buf = io.BytesIO()
        conv.save(buf, "WEBP", quality=78, alpha_quality=82, method=6)
        webp_bytes = buf.getvalue()
        if len(webp_bytes) < len(png_bytes):
            chosen_bytes = webp_bytes
            mime = "image/webp"
        else:
            chosen_bytes = png_bytes
            mime = "image/png"

    if name in need_alpha_box:
        dec = Image.open(io.BytesIO(chosen_bytes)).convert("RGBA")
        mask = dec.getchannel("A").point(lambda a: 255 if a > 8 else 0)
        bbox = mask.getbbox() or (0, 0, w, h)
        bounds_meta[name] = [bbox[0], bbox[1], bbox[2] - bbox[0], bbox[3] - bbox[1]]

    if name in core_set:
        pack_key = "core"
    else:
        pack_key = f"rest_{rest_toggle}"
        rest_toggle = 1 - rest_toggle

    target_buf = pack_blobs[pack_key]
    offset = len(target_buf)
    target_buf.extend(chosen_bytes)
    pack_idx = 0 if pack_key == "core" else (1 if pack_key == "rest_0" else 2)
    mime_idx = 1 if mime == "image/webp" else 0
    files_meta[name] = [pack_idx, offset, len(chosen_bytes), w, h, mime_idx]

(ASSETS / "pack_core.bin").write_bytes(pack_blobs["core"])
(ASSETS / "pack_rest_0.bin").write_bytes(pack_blobs["rest_0"])
(ASSETS / "pack_rest_1.bin").write_bytes(pack_blobs["rest_1"])

manifest_out = {
    "packs": ["pack_core.bin", "pack_rest_0.bin", "pack_rest_1.bin"],
    "mimes": ["image/png", "image/webp"],
    "files": files_meta,
    "bounds": bounds_meta,
    "animalRigs": rig_manifest,
}
(ASSETS / "pack_manifest.json").write_text(
    json.dumps(manifest_out, separators=(",", ":"), ensure_ascii=False), "utf-8"
)

print(f"pack_core.bin:   {len(pack_blobs['core'])/1024:7.1f} KB ({len(core_set)} core textures)")
print(f"pack_rest_0.bin: {len(pack_blobs['rest_0'])/1024:7.1f} KB")
print(f"pack_rest_1.bin: {len(pack_blobs['rest_1'])/1024:7.1f} KB")
print(f"pack_manifest:   {(ASSETS / 'pack_manifest.json').stat().st_size/1024:7.1f} KB")
print(f"Total packed:    {(len(pack_blobs['core'])+len(pack_blobs['rest_0'])+len(pack_blobs['rest_1']))/1048576:7.2f} MB")
