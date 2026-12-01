import os, glob, sys, json, cv2, numpy as np
from PIL import Image
from rembg import remove

INPUT_DIR = "raw_sheets"
OUTPUT_DIR = "assets"
BORDER_PX = 8
PAPER_COLOR = (247, 243, 232)
MERGE_GAP = 26
MIN_AREA = 2500
PLAYER_BOXES = [
    (37, 61, 252, 434),
    (338, 61, 252, 442),
    (607, 60, 271, 433),
    (44, 676, 269, 455),
    (306, 604, 255, 379),
    (575, 690, 310, 485),
]
SHEET_BOXES = {
    "autumn_trees_p0": [(x, y, 400, 448) for y in (0, 448) for x in (0, 400, 800)],
    "autumn_harvest_props": [(x, y, 400, 448) for y in (0, 448) for x in (0, 400, 800)],
    "farmer_wheat_anim": [(0, 0, 405, 768), (405, 0, 491, 768), (896, 0, 480, 768)],
    "farmer_corn_anim": [(0, 0, 375, 768), (375, 0, 339, 768), (714, 0, 320, 768), (1034, 0, 342, 768)],
    "farmer_pitchfork_anim": [(0, 0, 547, 768), (547, 0, 498, 768), (1045, 0, 331, 768)],
    "spring_trees_p1": [(x, y, 400, 448) for y in (0, 448) for x in (0, 400, 800)],
    "spring_flowers_p1": [(x, y, 400, 448) for y in (0, 448) for x in (0, 400, 800)],
    "spring_flowers_p2": [(x, y, 400, 448) for y in (0, 448) for x in (0, 400, 800)],
    "summer_cottage": [
        (278, 16, 476, 359),
        (816, 70, 186, 140),
        (22, 261, 114, 249),
        (784, 217, 217, 255),
        (172, 351, 96, 99),
        (276, 396, 80, 135),
        (368, 390, 351, 154),
        (679, 383, 224, 155),
    ],
}
# 桃樱两张表的笔画跨格，改用连通域盒（仍走白底去除）
WHITE_BACKGROUND_SHEETS = set(SHEET_BOXES) | {"spring_peach_forest", "spring_celestial_sakura"}

ANIMAL_RIGS = {
    "fox": {
        "source": os.path.join(OUTPUT_DIR, "小狐狸.png"),
        "box": (1060, 40, 1780, 470),
        "ground_y": 402,
        "height": 1.05,
        "parts": [
            ("leg_back_far", [(370,220),(420,215),(455,240),(440,270),(390,290),(340,305),(315,295),(345,270),(365,245)], (390,250), -3),
            ("tail", [(410,150),(455,120),(515,125),(570,150),(620,180),(670,205),(700,230),(700,250),(675,270),(620,265),(565,240),(515,220),(465,205),(430,190)], (440,180), -2),
            ("leg_front_far", [(155,205),(195,210),(225,235),(220,260),(185,280),(145,300),(110,315),(100,305),(125,280),(145,255),(150,230)], (175,245), -2),
            ("body", [(150,175),(185,135),(235,115),(300,115),(360,130),(420,150),(455,180),(460,220),(440,260),(390,280),(330,285),(270,275),(215,255),(175,235),(150,210)], (300,210), 0),
            ("leg_back_near", [(400,225),(450,230),(475,255),(458,290),(430,325),(420,360),(395,390),(365,392),(355,378),(380,350),(390,315),(370,285),(385,255)], (425,265), 2),
            ("leg_front_near", [(205,225),(250,230),(280,250),(270,275),(245,305),(220,335),(195,360),(170,365),(160,350),(185,330),(205,300),(215,270),(195,245)], (230,250), 3),
            ("head", [(40,170),(40,135),(65,105),(85,85),(80,45),(105,30),(135,55),(155,48),(175,30),(205,45),(220,85),(245,105),(260,140),(255,175),(235,210),(200,235),(150,240),(100,225),(60,205)], (200,155), 4),
        ],
    },
    "squirrel": {
        "source": os.path.join(OUTPUT_DIR, "小松鼠.png"),
        "box": (630, 70, 1270, 750),
        "ground_y": 649,
        "height": 1.15,
        "parts": [
            ("tail", [(300,170),(335,115),(390,85),(455,75),(520,90),(570,125),(600,175),(615,235),(610,300),(590,365),(560,425),(520,470),(465,505),(405,520),(355,505),(330,475),(320,435),(325,385),(320,335),(305,285),(295,225)], (340,420), -3),
            ("foot_far", [(245,500),(285,505),(325,530),(350,560),(355,585),(340,600),(305,605),(275,590),(255,565),(240,530)], (280,535), -2),
            ("body", [(145,250),(180,210),(230,190),(285,200),(330,235),(360,285),(380,345),(385,410),(365,470),(330,520),(285,550),(230,545),(190,515),(160,470),(145,410),(140,345),(140,295)], (275,370), 0),
            ("arm_far", [(195,270),(220,265),(245,285),(260,315),(250,345),(230,370),(210,375),(200,350),(205,320),(195,295)], (215,300), -1),
            ("foot_near", [(165,500),(210,500),(250,520),(285,550),(305,580),(295,600),(260,610),(220,600),(190,580),(170,550),(155,525)], (225,545), 2),
            ("arm_near", [(130,275),(160,265),(190,275),(215,295),(225,325),(215,355),(195,380),(170,395),(145,385),(130,360),(125,330),(120,300)], (180,320), 3),
            ("head", [(75,185),(85,150),(105,120),(125,95),(120,55),(140,35),(165,65),(185,55),(205,75),(225,105),(250,125),(270,155),(275,190),(260,225),(230,255),(190,270),(150,260),(115,240),(90,215)], (190,205), 4),
        ],
    },
    "dog_golden": {
        "source": os.path.join(OUTPUT_DIR, "小狗.png"),
        "box": (500, 10, 1380, 610),
        "ground_y": 567,
        "height": .95,
        "parts": [
            ("tail", [(590,210),(625,180),(665,155),(710,150),(755,165),(795,195),(825,230),(840,270),(830,305),(810,325),(790,315),(780,285),(760,250),(725,225),(685,220),(650,235),(620,255)], (630,230), -3),
            ("leg_back_far", [(570,320),(610,315),(650,330),(675,355),(665,390),(640,430),(620,480),(600,510),(570,515),(555,500),(575,460),(585,420),(570,380),(555,350)], (590,350), -2),
            ("leg_front_far", [(205,300),(245,295),(275,315),(285,345),(275,390),(255,440),(240,490),(215,510),(190,505),(185,490),(210,450),(220,410),(210,370),(195,330)], (250,340), -2),
            ("body", [(175,220),(215,180),(270,155),(340,150),(420,160),(490,180),(550,205),(595,240),(620,285),(615,335),(585,375),(530,400),(460,410),(390,400),(320,385),(260,360),(215,330),(180,290),(165,255)], (410,280), 0),
            ("leg_back_near", [(545,330),(585,325),(620,340),(640,370),(630,410),(610,450),(595,490),(570,515),(540,510),(530,495),(550,460),(560,420),(550,385),(535,355)], (650,355), 2),
            ("leg_front_near", [(245,320),(285,315),(315,335),(325,370),(315,410),(300,450),(290,490),(265,510),(240,505),(230,490),(250,455),(260,415),(250,380),(235,350)], (300,345), 3),
            ("head", [(35,175),(35,135),(55,100),(80,75),(115,55),(155,50),(195,65),(225,95),(245,130),(250,170),(240,210),(220,250),(190,290),(150,310),(110,300),(75,280),(50,250),(35,215)], (190,220), 4),
        ],
    },
    "dog_black": {
        "source": os.path.join(OUTPUT_DIR, "小狗.png"),
        "box": (630, 590, 1140, 980),
        "ground_y": 355,
        "height": .72,
        "parts": [
            ("tail", [(335,135),(360,110),(390,95),(420,90),(445,100),(460,120),(465,145),(450,165),(430,160),(410,145),(390,135),(370,140),(350,155),(340,175)], (360,140), -3),
            ("leg_back_far", [(315,185),(345,180),(370,195),(385,220),(380,250),(360,280),(340,300),(320,305),(305,295),(315,270),(325,240),(315,215),(305,200)], (320,205), -2),
            ("leg_front_far", [(105,180),(135,175),(155,190),(165,215),(155,245),(135,270),(115,290),(90,295),(80,285),(95,265),(105,240),(105,215),(95,195)], (135,205), -2),
            ("body", [(115,120),(150,90),(200,75),(250,80),(300,95),(345,120),(365,155),(365,195),(345,230),(310,255),(265,265),(215,255),(175,235),(145,205),(125,175),(115,150)], (250,170), 0),
            ("leg_back_near", [(275,190),(310,185),(335,200),(350,225),(345,255),(330,285),(315,315),(290,330),(270,325),(260,310),(275,285),(285,255),(280,225),(270,205)], (345,215), 2),
            ("leg_front_near", [(135,195),(165,190),(190,205),(200,230),(195,260),(185,290),(175,320),(150,335),(130,330),(120,315),(135,290),(145,260),(140,230),(130,210)], (165,210), 3),
            ("head", [(10,110),(15,80),(35,55),(60,35),(90,25),(120,35),(145,55),(160,85),(165,115),(155,145),(140,175),(115,195),(85,200),(60,185),(40,165),(25,140),(15,125)], (105,130), 4),
        ],
    },
}

os.makedirs(OUTPUT_DIR, exist_ok=True)

def add_paper_cutout_border(crop_rgba, border_px):
    pad = border_px + 10
    padded = cv2.copyMakeBorder(crop_rgba, pad, pad, pad, pad, cv2.BORDER_CONSTANT, value=(0, 0, 0, 0))
    alpha = padded[:, :, 3]
    mask = (alpha > 80).astype(np.uint8) * 255
    kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (border_px * 2 + 1, border_px * 2 + 1))
    dilated = cv2.dilate(mask, kernel, iterations=1)
    dilated = cv2.GaussianBlur(dilated, (3, 3), 0)
    paper_layer = np.zeros_like(padded)
    paper_layer[:, :, 0] = PAPER_COLOR[0]
    paper_layer[:, :, 1] = PAPER_COLOR[1]
    paper_layer[:, :, 2] = PAPER_COLOR[2]
    paper_layer[:, :, 3] = dilated
    return Image.alpha_composite(Image.fromarray(paper_layer, mode="RGBA"), Image.fromarray(padded, mode="RGBA"))

def remove_white_background(raw_img):
    rgb = np.array(raw_img.convert("RGB"), dtype=np.float32)
    border = np.concatenate([rgb[:10].reshape(-1, 3), rgb[-10:].reshape(-1, 3), rgb[:, :10].reshape(-1, 3), rgb[:, -10:].reshape(-1, 3)])
    bg = np.median(border, axis=0)
    dist = np.linalg.norm(rgb - bg, axis=2)
    near = (dist < 16).astype(np.uint8)
    _, labels = cv2.connectedComponents(near, connectivity=8)
    border_labels = np.unique(np.concatenate([labels[0], labels[-1], labels[:, 0], labels[:, -1]]))
    border_labels = border_labels[border_labels != 0]
    background = np.isin(labels, border_labels)
    soft = cv2.GaussianBlur(background.astype(np.float32), (0, 0), .8)
    alpha = np.ones_like(dist, dtype=np.float32)
    alpha[background] = 0
    alpha *= 1 - soft
    edge = (~background) & (near == 0) & (dist < 34)
    alpha[edge] = np.clip((dist[edge] - 10) / 24, 0, 1)
    clean = rgb.copy()
    valid = alpha > .05
    clean[valid] = (rgb[valid] - bg * (1 - alpha[valid, None])) / alpha[valid, None]
    return np.dstack([np.clip(clean, 0, 255).astype(np.uint8), np.clip(alpha * 255, 0, 255).astype(np.uint8)])


def trim_alpha(crop, margin=6):
    mask = (crop[:, :, 3] > 40).astype(np.uint8)
    count, labels, stats, _ = cv2.connectedComponentsWithStats(mask, connectivity=8)
    keep = np.zeros_like(mask, dtype=bool)
    for i in range(1, count):
        if stats[i, cv2.CC_STAT_AREA] >= 450:
            keep |= labels == i
    if not keep.any():
        return None
    crop = crop.copy()
    crop[~keep, 3] = 0
    ys, xs = np.where(crop[:, :, 3] > 8)
    left, top = max(0, xs.min() - margin), max(0, ys.min() - margin)
    right, bottom = min(crop.shape[1], xs.max() + margin + 1), min(crop.shape[0], ys.max() + margin + 1)
    return crop[top:bottom, left:right]


def make_window_glow(card_img):
    arr = np.array(card_img.convert("RGBA"), dtype=np.float32)
    r, g, b, a = arr[:, :, 0], arr[:, :, 1], arr[:, :, 2], arr[:, :, 3]
    warm_mask = (a > 128) & (r > 155) & (g > 115) & (b < 135) & ((r - b) > 45)
    glow = np.zeros_like(arr, dtype=np.uint8)
    glow[:, :, 3] = 255
    glow[warm_mask, 0] = 255
    glow[warm_mask, 1] = 212
    glow[warm_mask, 2] = 115
    return Image.fromarray(glow, mode="RGBA")

def partition_animal_parts(rgba, parts):
    foreground = rgba[:, :, 3] > 12
    owner = np.zeros(rgba.shape[:2], dtype=np.int16)
    seeds = []
    for index, (_, polygon, _, _) in enumerate(parts, start=1):
        seed = np.zeros_like(owner, dtype=np.uint8)
        cv2.fillPoly(seed, [np.array(polygon, dtype=np.int32)], 1)
        seed = (seed > 0) & foreground
        owner[seed] = index
        seeds.append(seed)
    fixed = owner > 0
    nearest = np.full(rgba.shape[:2], np.inf, dtype=np.float32)
    for index, seed in enumerate(seeds, start=1):
        distance = cv2.distanceTransform((~seed).astype(np.uint8), cv2.DIST_L2, 5)
        take = (~fixed) & (distance < nearest)
        owner[take] = index
        nearest[take] = distance[take]
    masks = []
    for index in range(1, len(parts) + 1):
        mask = cv2.GaussianBlur((owner == index).astype(np.float32), (0, 0), .55)
        masks.append(np.clip(mask, 0, 1))
    return masks


def process_animal_rigs():
    manifest = {}
    for kind, config in ANIMAL_RIGS.items():
        print(f"正在分割 3D 动物部件: {kind}", flush=True)
        raw = Image.open(config["source"]).convert("RGBA").crop(config["box"])
        rgba = remove_white_background(raw)
        binary = (rgba[:, :, 3] > 40).astype(np.uint8)
        count, labels, stats, _ = cv2.connectedComponentsWithStats(binary, connectivity=8)
        if count > 1:
            largest = 1 + int(np.argmax(stats[1:, cv2.CC_STAT_AREA]))
            rgba[labels != largest, 3] = 0
        masks = partition_animal_parts(rgba, config["parts"])
        entry = {
            "width": raw.width,
            "sourceHeight": raw.height,
            "groundY": config["ground_y"],
            "height": config["height"],
            "parts": {},
        }
        for (name, _, anchor, layer), mask in zip(config["parts"], masks):
            part = rgba.copy()
            part[:, :, 3] = np.clip(rgba[:, :, 3].astype(np.float32) * mask, 0, 255).astype(np.uint8)
            out_path = os.path.join(OUTPUT_DIR, f"{kind}_rig_{name}.png")
            Image.fromarray(part, mode="RGBA").save(out_path, "PNG")
            entry["parts"][name] = {"anchor": list(anchor), "layer": layer}
            print(f"  ✓ 生成: {out_path}", flush=True)
        manifest[kind] = entry
    manifest_path = os.path.join(OUTPUT_DIR, "animal_rig_manifest.json")
    with open(manifest_path, "w", encoding="utf-8") as handle:
        json.dump(manifest, handle, ensure_ascii=False, indent=2)
    print(f"  ✓ 生成: {manifest_path}", flush=True)


def process_sheet(img_path):
    base_name = os.path.splitext(os.path.basename(img_path))[0]
    print(f"正在处理: {base_name} (首次运行下载模型可能需要一会)...", flush=True)
    raw_img = Image.open(img_path).convert("RGBA")
    rgba = remove_white_background(raw_img) if base_name in WHITE_BACKGROUND_SHEETS else np.array(remove(raw_img))
    alpha = rgba[:, :, 3]
    binary = (alpha > 100).astype(np.uint8) * 255
    if base_name == "player_girl":
        boxes = PLAYER_BOXES
    elif base_name in SHEET_BOXES:
        boxes = SHEET_BOXES[base_name]
    else:
        merge_kernel = cv2.getStructuringElement(cv2.MORPH_ELLIPSE, (MERGE_GAP, MERGE_GAP))
        merged = cv2.dilate(binary, merge_kernel, iterations=1)
        num_labels, _, stats, _ = cv2.connectedComponentsWithStats(merged, connectivity=8)
        boxes = [(stats[i][0], stats[i][1], stats[i][2], stats[i][3]) for i in range(1, num_labels) if stats[i][4] >= MIN_AREA]
        boxes.sort(key=lambda b: (b[1] // 220, b[0]))
    for idx, (x, y, w, h) in enumerate(boxes, start=1):
        crop = rgba[y:y+h, x:x+w]
        if base_name in WHITE_BACKGROUND_SHEETS:
            crop = trim_alpha(crop)
            if crop is None:
                continue
        card = add_paper_cutout_border(crop, BORDER_PX)
        out_path = os.path.join(OUTPUT_DIR, f"{base_name}_{idx:02d}.png")
        card.save(out_path, "PNG")
        print(f"  ✓ 生成: {out_path}", flush=True)
        if "buildings" in base_name or (base_name == "summer_cottage" and idx == 1):
            make_window_glow(card).save(os.path.join(OUTPUT_DIR, f"{base_name}_{idx:02d}_glow.png"), "PNG")

if __name__ == "__main__":
    if "--animal-rigs" in sys.argv:
        process_animal_rigs()
        print("🎉 动物部件全部分割完成！", flush=True)
    else:
        sheets = sorted(
            glob.glob(os.path.join(INPUT_DIR, "*.png")) +
            glob.glob(os.path.join(INPUT_DIR, "*.jpg")) +
            glob.glob(os.path.join(INPUT_DIR, "*.jpeg")) +
            glob.glob(os.path.join(INPUT_DIR, "*.webp"))
        )
        if len(sys.argv) > 1:
            wanted = {os.path.basename(arg) for arg in sys.argv[1:]}
            sheets = [s for s in sheets if os.path.basename(s) in wanted]
        print(f"找到 {len(sheets)} 张素材表", flush=True)
        for s in sheets:
            process_sheet(s)
        print("🎉 全部完成！", flush=True)
