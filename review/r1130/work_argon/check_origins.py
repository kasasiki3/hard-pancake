import json
import math
import os
import sys
import pcbnew

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
PCB_PATH = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
EDA_CACHE = os.path.join(ROOT, "tools", "build", "eda")
JLC_DIR = os.path.join(ROOT, "review", "r1130", "jlc")

sys.path.insert(0, os.path.join(ROOT, "tools"))
import export_jlc

b = pcbnew.LoadBoard(PCB_PATH)

print("=== 全フットプリントの KiCad原点 vs EasyEDA原点 のズレ検証 ===")
seen = set()
for fp in sorted(b.GetFootprints(), key=lambda f: f.GetReference()):
    ref = fp.GetReference()
    f_lcsc = fp.GetField("LCSC") if hasattr(fp, "GetField") else None
    lcsc = f_lcsc.GetText() if f_lcsc else ""
    if not lcsc:
        continue
    name = fp.GetFPID().GetLibItemName().wx_str()
    if (name, lcsc) in seen:
        continue
    seen.add((name, lcsc))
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
            epads.setdefault(num, []).append(((x - hx) * 0.254, (y - hy) * 0.254))

    # KiCad 0-deg local pad coordinates (y down)
    o = fp.GetPosition()
    ang = -math.radians(fp.GetOrientationDegrees())
    c, s = math.cos(-ang), math.sin(-ang)
    kpads = {}
    for p in fp.Pads():
        num = p.GetNumber()
        if not num:
            continue
        # For U2 pad 49, only take the main 5.15x5.15 pad
        if num == "49" and pcbnew.ToMM(p.GetSize().x) < 2.0:
            continue
        q = p.GetPosition()
        dx, dy = pcbnew.ToMM(q.x - o.x), pcbnew.ToMM(q.y - o.y)
        kx, ky = dx * c - dy * s, dx * s + dy * c
        kpads.setdefault(num, []).append((kx, ky))

    rot_corr = export_jlc.ROT.get(lcsc, 0)
    # In export_jlc.py, when KiCad orientation is 0 deg:
    # CPL pos = KiCad_pos + OFS (with y inverted in pos.csv, so in y-down board coords: cpl_x = kx + ofs_x, cpl_y = ky + ofs_y)
    # CPL rot = 0 + rot_corr
    # An EasyEDA pad (ex, ey) rotated by rot_corr CCW in y-down:
    rc = math.radians(rot_corr)
    cr, sr = math.cos(rc), math.sin(rc)

    ofs_x, ofs_y = export_jlc.OFS.get(lcsc, (0.0, 0.0))

    diffs = []
    for num, kpts in kpads.items():
        enum = "4" if (lcsc == "C58069" and num == "2") else num
        if enum not in epads:
            continue
        epts = [(ofs_x + ex * cr + ey * sr, ofs_y - ex * sr + ey * cr) for ex, ey in epads[enum]]
        # average over same-numbered pads
        kx_avg = sum(p[0] for p in kpts) / len(kpts)
        ky_avg = sum(p[1] for p in kpts) / len(kpts)
        ex_avg = sum(p[0] for p in epts) / len(epts)
        ey_avg = sum(p[1] for p in epts) / len(epts)
        diffs.append((num, kx_avg - ex_avg, ky_avg - ey_avg))

    if diffs:
        avg_dx = sum(d[1] for d in diffs) / len(diffs)
        avg_dy = sum(d[2] for d in diffs) / len(diffs)
        max_d = max(math.hypot(d[1], d[2]) for d in diffs)
        print(f"{ref:<4} {lcsc:<10} {name:<35}: rot_corr={rot_corr:3d}° cur_OFS=({ofs_x:5.2f},{ofs_y:5.2f}) | mean_shift(K-E)=({avg_dx:+6.3f},{avg_dy:+6.3f})mm max_pad_diff={max_d:.3f}mm")
