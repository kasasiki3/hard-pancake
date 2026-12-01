import json
import os
import pcbnew

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
PCB_PATH = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
EDA_CACHE = os.path.join(ROOT, "tools", "build", "eda")

d = json.load(open(os.path.join(EDA_CACHE, "C145537.json"), encoding="utf-8"))["result"]["packageDetail"]
ds = d["dataStr"]
hx, hy = float(ds["head"]["x"]), float(ds["head"]["y"])
print("EasyEDA title:", d["title"])
print("EasyEDA head:", hx, hy)
for s in ds["shape"]:
    if s.startswith("PAD~"):
        a = s.split("~")
        x, y, w, h, num = float(a[2]), float(a[3]), float(a[4]), float(a[5]), a[8]
        ex, ey = (x - hx) * 0.254, (y - hy) * 0.254
        ew, eh = w * 0.254, h * 0.254
        print(f"  EasyEDA PAD {num}: center=({ex:+.3f}, {ey:+.3f}) size=({ew:.3f}x{eh:.3f}) y_range=[{ey-eh/2:+.3f}, {ey+eh/2:+.3f}]")

b = pcbnew.LoadBoard(PCB_PATH)
for fp in b.GetFootprints():
    if fp.GetReference() == "Q1":
        # Q1 is at 90 deg, let's get 0 deg local coords
        o = fp.GetPosition()
        import math
        ang = -math.radians(fp.GetOrientationDegrees())
        c, s = math.cos(-ang), math.sin(-ang)
        print("\nKiCad Q1 (unrotated to 0 deg):")
        for p in fp.Pads():
            q = p.GetPosition()
            dx, dy = pcbnew.ToMM(q.x - o.x), pcbnew.ToMM(q.y - o.y)
            kx, ky = dx * c - dy * s, dx * s + dy * c
            sz = p.GetSize()
            kw, kh = pcbnew.ToMM(sz.x), pcbnew.ToMM(sz.y)
            print(f"  KiCad PAD {p.GetNumber()}: center=({kx:+.3f}, {ky:+.3f}) size=({kw:.3f}x{kh:.3f}) x_range=[{kx-kw/2:+.3f}, {kx+kw/2:+.3f}]")
        break
