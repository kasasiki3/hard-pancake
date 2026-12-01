import csv
import json
import math
import os
import sys
import urllib.request
import pcbnew

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
PCB_PATH = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
JLC_DIR = os.path.join(ROOT, "review", "r1130", "jlc")
WORK_CACHE = os.path.join(ROOT, "review", "r1130", "work_argon", "eda_cache")
OLD_CACHE = os.path.join(ROOT, "tools", "build", "eda")

sys.path.insert(0, os.path.join(ROOT, "tools"))
import export_jlc

b = pcbnew.LoadBoard(PCB_PATH)
with open(os.path.join(JLC_DIR, "pancake_cpl_jlc.csv"), encoding="utf-8-sig") as f:
    cpl_map = {r["Designator"]: r for r in csv.DictReader(f)}

print("=== 全128個（44種）PCBA実装部品のCPL配置 vs KiCad基板パッド 誤差一覧 ===")
seen_lcsc = {}
for fp in sorted(b.GetFootprints(), key=lambda f: f.GetReference()):
    ref = fp.GetReference()
    if ref not in cpl_map:
        continue
    f_lcsc = fp.GetField("LCSC") if hasattr(fp, "GetField") else None
    lcsc = f_lcsc.GetText() if f_lcsc else ""
    cf = os.path.join(OLD_CACHE, lcsc + ".json")
    if not os.path.exists(cf):
        cf = os.path.join(WORK_CACHE, lcsc + ".json")
    d = json.load(open(cf, encoding="utf-8"))["result"]["packageDetail"]
    ds = d["dataStr"]
    hx, hy = float(ds["head"]["x"]), float(ds["head"]["y"])
    epads = {}
    for s in ds["shape"]:
        if s.startswith("PAD~"):
            a = s.split("~")
            x, y, num = float(a[2]), float(a[3]), a[8]
            epads.setdefault(num, []).append(((x - hx) * 0.254, (y - hy) * 0.254))

    cpl_row = cpl_map[ref]
    cpl_x = float(cpl_row["Mid X"].replace("mm", ""))
    cpl_y = -float(cpl_row["Mid Y"].replace("mm", ""))
    cpl_rot = float(cpl_row["Rotation"])

    rad = math.radians(cpl_rot)
    c, s = math.cos(rad), math.sin(rad)
    placed_epads = {}
    for num, pts in epads.items():
        placed_epads[num] = [(cpl_x + ex * c + ey * s, cpl_y - ex * s + ey * c) for ex, ey in pts]

    kpads = {}
    for p in fp.Pads():
        num = p.GetNumber()
        if not num:
            continue
        if num == "49" and pcbnew.ToMM(p.GetSize().x) < 2.0:
            continue
        q = p.GetPosition()
        kpads.setdefault(num, []).append((pcbnew.ToMM(q.x), pcbnew.ToMM(q.y)))

    name = fp.GetFPID().GetLibItemName().wx_str()
    is_2pin_passive = name.startswith(("R_0", "C_0", "C_1", "R_1", "R_2")) and not name.startswith("CP_")
    all_epts = [pt for epts in placed_epads.values() for pt in epts]

    max_err = 0.0
    for num, kpts in kpads.items():
        if is_2pin_passive or lcsc == "C318884": # SW1 4-pad symmetric
            for kx, ky in kpts:
                err = min(math.hypot(kx - ex, ky - ey) for ex, ey in all_epts)
                max_err = max(max_err, err)
        else:
            enum = "4" if (lcsc == "C58069" and num == "2") else num
            target_epts = placed_epads.get(enum, [])
            for kx, ky in kpts:
                err = min(math.hypot(kx - ex, ky - ey) for ex, ey in target_epts)
                max_err = max(max_err, err)

    if lcsc not in seen_lcsc or max_err > seen_lcsc[lcsc][1]:
        seen_lcsc[lcsc] = (ref, max_err, name)

for lcsc, (ref, err, name) in sorted(seen_lcsc.items(), key=lambda x: -x[1][1]):
    print(f"  {lcsc:<10} (例:{ref:<4} {name:<35}): max_pad_err = {err:.3f} mm")
