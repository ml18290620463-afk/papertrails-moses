#!/usr/bin/env python3
"""Rebuild source-art cutouts and window masks, preserving replaced assets."""

from datetime import datetime
from hashlib import sha256
from io import BytesIO
from pathlib import Path
import json
import shutil

import numpy as np
from PIL import Image, ImageDraw, ImageFont
from scipy import ndimage

ROOT = Path(__file__).resolve().parent
ASSETS = ROOT / "assets"
SOURCES = ROOT / "raw_sheets"
CONTACT = ROOT / "assets_contact_sheet.png"
PAPER = (247, 243, 232)
PAD = 8
# Numbering is explicit: connected-component ordering previously lost subjects.
CUTOUTS = (
    ("summer_props_01.png", "summer_props.png", (50, 65, 370, 455), "Willow"),
    ("summer_props_02.png", "summer_props.png", (420, 20, 820, 540), "Oak"),
    ("summer_props_03.png", "summer_props.png", (890, 175, 1210, 330), "Boat"),
    ("summer_props_04.png", "summer_props.png", (100, 550, 315, 805), "Pair of children"),
    ("summer_props_05.png", "summer_props.png", (535, 625, 735, 790), "Dog"),
    ("winter_props_01.png", "winter_props.png", (80, 55, 400, 500), "Snowy pine"),
    ("winter_props_02.png", "winter_props.png", (450, 30, 825, 805), "Tall white tree"),
    ("winter_props_03.png", "winter_props.png", (840, 245, 1235, 435), "Fence"),
    ("winter_props_04.png", "winter_props.png", (140, 565, 365, 805), "Pair of children"),
    ("winter_props_05.png", "winter_props.png", (925, 615, 1125, 780), "Dog"),
    ("winter_buildings_03.png", "winter_buildings.png", (85, 610, 555, 830), "Horse + red sleigh"),
)


def digest(path):
    return sha256(path.read_bytes()).hexdigest()


def png_bytes(image):
    output = BytesIO()
    image.save(output, format="PNG", optimize=True)
    return output.getvalue()


def background_field(rgb):
    """Fit a gentle local gradient to key-colored pixels, not to pale artwork."""
    height, width = rgb.shape[:2]
    border = np.concatenate((rgb[:5].reshape(-1, 3), rgb[-5:].reshape(-1, 3),
                             rgb[:, :5].reshape(-1, 3), rgb[:, -5:].reshape(-1, 3)))
    key = np.median(border, axis=0)
    y, x = np.mgrid[-1:1:complex(height), -1:1:complex(width)]
    basis = np.stack((np.ones_like(x), x, y), axis=-1)
    # Background noise is < 6 RGB units on these sheets. Near-key selection
    # keeps the blue-gray fit independent of white twigs and the gray fence.
    near_key = np.linalg.norm(rgb - key, axis=-1) < 6
    coefficients = np.linalg.lstsq(basis[near_key], rgb[near_key], rcond=None)[0]
    fitted = basis @ coefficients
    return np.clip(fitted, key - 5, key + 5), key


def extract(sheet, box, name):
    rgb = np.asarray(sheet.crop(box).convert("RGB"), dtype=np.float64)
    background, key = background_field(rgb)
    distance = np.linalg.norm(rgb - background, axis=-1)
    # No luminance/white key is applied to winter sheets: white branches stay.
    amount = np.clip((distance - 7.0) / 13.0, 0, 1)
    alpha = amount * amount * (3 - 2 * amount)
    labels, count = ndimage.label(alpha > 0, structure=np.ones((3, 3)))
    areas = np.bincount(labels.ravel(), minlength=count + 1)
    keep = areas >= 4  # retain small leaves/twig fragments; drop isolated specks
    keep[0] = False
    alpha *= keep[labels]
    # Color key alone cannot distinguish the driver's blue-gray trousers from
    # blue-gray background. Restore only enclosed patches inside this verified
    # clothing ROI, not the intentional gaps in the reins or sleigh runners.
    if name == "winter_buildings_03.png":
        holes, _ = ndimage.label(alpha < 0.99)
        for label, region in enumerate(ndimage.find_objects(holes), 1):
            top, bottom = region[0].start + box[1], region[0].stop + box[1]
            left, right = region[1].start + box[0], region[1].stop + box[0]
            if 360 <= left < right <= 409 and 703 <= top < bottom <= 749:
                alpha[holes == label] = 1
    # Opaque interiors must not acquire transparency from similar gray paint.
    solid = ndimage.binary_erosion(alpha > 0.5, iterations=2)
    alpha[solid] = 1
    # Refine the one-pixel antialiased boundary with a nearby opaque paint color.
    # RGB-distance thresholding alone leaves white/blue source-background fringes.
    trusted = ndimage.binary_erosion(alpha >= 0.99)
    _, nearest = ndimage.distance_transform_edt(~trusted, return_indices=True)
    foreground = rgb[nearest[0], nearest[1]]
    direction = foreground - background
    projected = np.sum((rgb - background) * direction, axis=-1) / np.maximum(
        np.sum(direction * direction, axis=-1), 1)
    edge = (~trusted) & (alpha > 0)
    alpha[edge] = np.minimum(alpha[edge], np.clip(projected[edge], 0, 1))
    if not np.any(alpha > 0.5):
        raise ValueError(f"Empty extraction for crop {box}")
    if any(np.any(edge > 0.1) for edge in (alpha[0], alpha[-1], alpha[:, 0], alpha[:, -1])):
        raise ValueError(f"Crop clips foreground: {box}; enlarge source crop")

    # Remove the keyed color from partially covered edge pixels before feathering.
    # This prevents a blue-gray fringe on the white tree and the sleigh reins.
    straight = np.clip((rgb - background * (1 - alpha[..., None])) /
                       np.maximum(alpha[..., None], 0.05), 0, 255)
    straight[alpha == 0] = PAPER
    alpha = ndimage.gaussian_filter(alpha, sigma=0.35)
    alpha[alpha < 1 / 255] = 0
    rgba = np.dstack((straight, alpha * 255)).round().astype(np.uint8)
    art = Image.fromarray(rgba)
    bbox = art.getbbox()
    art = art.crop(bbox)
    padded = Image.new("RGBA", (art.width + PAD * 2, art.height + PAD * 2))
    padded.paste(art, (PAD, PAD))

    a = np.asarray(padded.getchannel("A"), dtype=np.float64) / 255
    # A single-pixel cross gives a thin rim, not the old 8 px sticker halo.
    rim = ndimage.maximum_filter(a, footprint=ndimage.generate_binary_structure(2, 1))
    rim = ndimage.gaussian_filter(rim, sigma=0.4)
    rim[rim < 1 / 255] = 0
    paper = Image.new("RGBA", padded.size, PAPER + (0,))
    paper.putalpha(Image.fromarray(np.round(rim * 255).astype(np.uint8)))
    result = Image.alpha_composite(paper, padded)
    final = np.asarray(result)
    assert final[..., 3].min() == 0 and final[..., 3].max() == 255
    assert np.count_nonzero(final[..., 3]) < final.shape[0] * final.shape[1] * 0.95
    return result, {"key_rgb": key.tolist(), "size": list(result.size),
                    "source_art_bbox": [box[0] + bbox[0], box[1] + bbox[1],
                                        box[0] + bbox[2], box[1] + bbox[3]]}


def contact_sheet(images):
    """Native-size or downscaled previews on light/dark checks, plus twig detail."""
    cell_w, cell_h = 430, 440
    sheet = Image.new("RGB", (cell_w * 4, cell_h * 4), "#e5dfd2")
    draw = ImageDraw.Draw(sheet)
    font = ImageFont.load_default(size=17)
    small = ImageFont.load_default(size=14)
    entries = [(name, title, images[name]) for name, _, _, title in CUTOUTS]
    entries += [("ground_dual.png", "Square dual-season ground", images["ground_dual.png"]),
                ("sky_panorama.png", "Wide landscape panorama", images["sky_panorama.png"])]
    tree = images["winter_props_02.png"]
    entries += [("WHITE TREE DETAIL", "Upper branches at 100%", tree.crop((0, 0, tree.width, 335))),
                ("SLEIGH DETAIL", "Harness and riders at 100%",
                 images["winter_buildings_03.png"].crop((0, 0, 395, 260)))]
    for index, (name, title, image) in enumerate(entries):
        x, y = (index % 4) * cell_w, (index // 4) * cell_h
        draw.text((x + 14, y + 10), name, fill="#302e2b", font=font)
        draw.text((x + 14, y + 34), f"{title} | {image.width} x {image.height}",
                  fill="#55534e", font=small)
        left, top = x + 12, y + 62
        width, height = cell_w - 24, cell_h - 75
        tile = Image.new("RGBA", (width, height))
        tile_draw = ImageDraw.Draw(tile)
        for yy in range(0, height, 18):
            for xx in range(0, width, 18):
                colors = ((225, 228, 217), (208, 214, 202)) if xx < width // 2 else (
                    (49, 66, 66), (59, 77, 77))
                color = colors[(xx // 18 + yy // 18) % 2]
                tile_draw.rectangle((xx, yy, xx + 17, yy + 17), fill=color + (255,))
        preview = image.convert("RGBA").copy()
        preview.thumbnail((width - 16, height - 16), Image.Resampling.LANCZOS)
        tile.alpha_composite(preview, ((width - preview.width) // 2, (height - preview.height) // 2))
        sheet.paste(tile.convert("RGB"), (left, top))
    draw.text((cell_w * 3 + 16, cell_h * 3 + 80), "Original artwork / color-key repair\n"
              "Light + dark checks show transparency.\n"
              "Thin warm rim; no model downloads.\n"
              "Other buildings + glow maps untouched.", fill="#302e2b", font=font, spacing=12)
    return sheet


def main():
    if not ASSETS.is_dir() or not SOURCES.is_dir():
        raise FileNotFoundError("Expected assets and raw_sheets beside this script")
    target_names = {item[0] for item in CUTOUTS} | {"ground_dual.png", "sky_panorama.png"}
    protected = {p: digest(p) for p in ASSETS.glob("*.png") if p.name not in target_names}
    sources = {}
    for name in {item[1] for item in CUTOUTS}:
        with Image.open(SOURCES / name) as image:
            sources[name] = image.convert("RGB")
        expected = (1200, 896) if name == "winter_buildings.png" else (1264, 848)
        if sources[name].size != expected:
            raise ValueError(f"Unexpected source dimensions: {name}")

    images, details = {}, {}
    for name, source, box, title in CUTOUTS:
        images[name], stats = extract(sources[source], box, name)
        details[name] = {"source": source, "crop": box, "subject": title, **stats}
    ground_path, sky_path = ASSETS / "ground_dual.png", ASSETS / "sky_panorama.png"
    with Image.open(ground_path) as ground, Image.open(sky_path) as sky:
        sizes = ground.size, sky.size
        if sizes == ((2064, 512), (1024, 1024)):
            backgrounds = {"ground_dual.png": sky_path.read_bytes(),
                           "sky_panorama.png": ground_path.read_bytes()}
            swapped = True
        elif sizes == ((1024, 1024), (2064, 512)):
            backgrounds = {"ground_dual.png": ground_path.read_bytes(),
                           "sky_panorama.png": sky_path.read_bytes()}
            swapped = False
        else:
            raise ValueError(f"Unexpected ground/sky dimensions: {sizes}")
    for name, data in backgrounds.items():
        with Image.open(BytesIO(data)) as image:
            images[name] = image.copy()

    payloads = {ASSETS / name: png_bytes(images[name]) for name, _, _, _ in CUTOUTS}
    if swapped:
        payloads.update({ASSETS / name: data for name, data in backgrounds.items()})
    payloads[CONTACT] = png_bytes(contact_sheet(images))

    stamp = datetime.now().astimezone().strftime("%Y%m%dT%H%M%S-%f%z")
    backup = ASSETS / f"backup-{stamp}"
    backup.mkdir()
    originals = {}
    # Finish and verify every backup before writing any repaired output.
    for path in payloads:
        if path.exists():
            destination = backup / path.name
            shutil.copy2(path, destination)
            original_hash = digest(path)
            if digest(destination) != original_hash:
                raise IOError(f"Backup verification failed: {path}")
            originals[str(path.relative_to(ROOT))] = original_hash
    manifest = {"created": stamp, "original_sha256": originals,
                "source_sha256": {name: digest(SOURCES / name) for name in sources},
                "protected_sha256": {str(p.relative_to(ROOT)): h for p, h in protected.items()},
                "swapped_backgrounds": swapped, "cutouts": details,
                "output_sha256": {str(p.relative_to(ROOT)): sha256(b).hexdigest()
                                  for p, b in payloads.items()}}
    (backup / "repair_manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    for path, data in payloads.items():
        temporary = path.with_name(f".{path.name}.{stamp}.tmp")
        try:
            temporary.write_bytes(data)
            temporary.replace(path)
        finally:
            temporary.unlink(missing_ok=True)
        with Image.open(path) as image:
            image.verify()
        if digest(path) != sha256(data).hexdigest():
            raise IOError(f"Output verification failed: {path}")
        print(f"WROTE {path}")
    for path, before in protected.items():
        if digest(path) != before:
            raise IOError(f"Unrelated asset changed: {path}")
    print(f"BACKUP {backup}")
    print(f"Verified {len(CUTOUTS)} transparent cutouts; {len(protected)} unrelated PNGs unchanged.")
    print(f"Background swap: {'performed byte-for-byte' if swapped else 'already correct; skipped'}.")
    for name, stats in details.items():
        print(f"  {name}: {stats['size'][0]}x{stats['size'][1]} - {stats['subject']}")


def repair_glows():
    windows = {
        "summer_buildings_01": [(93, 171, 121, 201), (204, 169, 235, 211),
                                (302, 166, 331, 209), (91, 240, 121, 282),
                                (160, 252, 184, 285), (344, 252, 375, 300)],
        "summer_buildings_02": [(77, 215, 97, 233), (172, 223, 192, 241),
                                (112, 276, 132, 301), (413, 86, 436, 113)],
        "summer_buildings_03": [(86, 132, 107, 170), (183, 130, 202, 170),
                                (80, 241, 98, 265), (291, 159, 306, 187),
                                (384, 135, 400, 157)],
        "winter_buildings_02": [(80, 188, 96, 216), (173, 193, 189, 220),
                                (291, 114, 303, 136), (272, 187, 286, 211),
                                (317, 177, 329, 199)],
    }
    backup = ASSETS / datetime.now().astimezone().strftime("backup-glows-%Y%m%dT%H%M%S-%f")
    backup.mkdir()
    for name, boxes in windows.items():
        original = np.asarray(Image.open(ASSETS / f"{name}.png").convert("RGBA"))
        glow_path = ASSETS / f"{name}_glow.png"
        shutil.copy2(glow_path, backup / glow_path.name)
        mask = np.zeros(original.shape[:2], dtype=bool)
        for x0, y0, x1, y1 in boxes:
            mask[y0:y1, x0:x1] = True
        luminance = original[..., :3].mean(axis=2)
        mask &= (luminance < (110 if name.startswith("summer") else 125)) & (original[..., 3] > 128)
        glow = np.zeros_like(original)
        glow[..., 3] = 255
        glow[mask, :3] = (255, 204, 120)
        Image.fromarray(glow).save(glow_path)
        print(f"WINDOWS {name}: {np.count_nonzero(mask)} lit pixels")


if __name__ == "__main__":
    main()
    repair_glows()
