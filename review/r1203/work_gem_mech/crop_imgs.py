from PIL import Image
import os

base = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\review\r1203\img"
out = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\review\r1203\work_gem_mech"

for name in ["F.Cu.png", "B.Cu.png", "F.Fab.png"]:
    img = Image.open(os.path.join(base, name))
    # Find non-white bounding box
    bg = Image.new(img.mode, img.size, (255, 255, 255) if img.mode == "RGB" else (255, 255, 255, 255))
    # convert to RGB
    rgb = img.convert("RGB")
    import numpy as np
    arr = np.array(rgb)
    mask = np.any(arr < 250, axis=2)
    ys, xs = np.where(mask)
    y0, y1 = max(0, ys.min() - 20), min(arr.shape[0], ys.max() + 20)
    x0, x1 = max(0, xs.min() - 20), min(arr.shape[1], xs.max() + 20)
    cropped = rgb.crop((x0, y0, x1, y1))
    cropped.save(os.path.join(out, "crop_" + name))
    print(f"Saved crop_{name}: {cropped.size}")
