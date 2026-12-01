import json
import math
import os
import pcbnew

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
PCB_PATH = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
EDA_CACHE = os.path.join(ROOT, "tools", "build", "eda")
JLC_DIR = os.path.join(ROOT, "review", "r1130", "jlc")

import csv
with open(os.path.join(JLC_DIR, "pancake_cpl_jlc.csv"), encoding="utf-8-sig") as f:
    cpl_map = {r["Designator"]: r for r in csv.DictReader(f)}

b = pcbnew.LoadBoard(PCB_PATH)
target_refs = ["C1", "D1", "D2", "D3", "D4", "D6", "D7", "D8", "D10", "L1", "Q1", "Q2", "Q7", "R11", "SW1", "U1", "U2", "U3", "U4", "U5", "U6", "U7", "U10", "Y1", "J1", "J5", "J7", "J8"]

for fp in sorted(b.GetFootprints(), key=lambda f: f.GetReference()):
    ref = fp.GetReference()
    if ref not in target_refs:
        continue
    f_lcsc = fp.GetField("LCSC") if hasattr(fp, "GetField") else None
    lcsc = f_lcsc.GetText() if f_lcsc else ""
    eda_file = os.path.join(EDA_CACHE, lcsc + ".json")
    if not os.path.exists(eda_file):
        continue
    d = json.load(open(eda_file, encoding="utf-8"))["result"]["packageDetail"]
    ds = d["dataStr"]
    hx, hy = float(ds["head"]["x"]), float(ds["head"]["y"])
    epads = {}
    for s in ds["shape"]:
        if s.startswith("PAD~"):
            a = s.split("~")
            x, y, num = float(a[2]), float(a[3]), a[8]
            w, h = float(a[4]) * 0.254, float(a[5]) * 0.254
            epads.setdefault(num, []).append(((x - hx) * 0.254, (y - hy) * 0.254, w, h))

    if ref in cpl_map:
        cpl_row = cpl_map[ref]
        cpl_x = float(cpl_row["Mid X"].replace("mm", ""))
        cpl_y = -float(cpl_row["Mid Y"].replace("mm", ""))
        cpl_rot = float(cpl_row["Rotation"])
    else:
        pos = fp.GetPosition()
        cpl_x, cpl_y = pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y)
        cpl_rot = fp.GetOrientationDegrees()

    rad = math.radians(cpl_rot)
    c, s = math.cos(rad), math.sin(rad)

    print(f"=== {ref} ({lcsc}) KiCad_pos=({pcbnew.ToMM(fp.GetPosition().x):.2f}, {pcbnew.ToMM(fp.GetPosition().y):.2f}) KiCad_rot={fp.GetOrientationDegrees():.0f} | CPL=({cpl_x:.2f}, {cpl_y:.2f}) CPL_rot={cpl_rot:.0f} ===")
    for p in fp.Pads():
        num = p.GetNumber()
        q = p.GetPosition()
        kx, ky = pcbnew.ToMM(q.x), pcbnew.ToMM(q.y)
        sz = p.GetSize()
        kw, kh = pcbnew.ToMM(sz.x), pcbnew.ToMM(sz.y)
        print(f"  KiCad   pad {num:<3}: ({kx:6.2f}, {ky:6.2f}) size=({kw:.2f}x{kh:.2f})")
    for num, pts in sorted(epads.items()):
        for ex, ey, ew, eh in pts:
            rx = cpl_x + ex * c + ey * s
            ry = cpl_y - ex * s + ey * c
            print(f"  EasyEDA pad {num:<3}: ({rx:6.2f}, {ry:6.2f}) [local=({ex:5.2f},{ey:5.2f}) size=({ew:.2f}x{eh:.2f})]")
