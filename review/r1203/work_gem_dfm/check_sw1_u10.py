import json, math, os
import pcbnew

ROOT = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ"
PCB = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
EDA_CACHE = os.path.join(ROOT, "tools", "build", "eda")

b = pcbnew.LoadBoard(PCB)
fp_map = {fp.GetReference(): fp for fp in b.GetFootprints()}

def inspect(ref, lcsc, cpl_x, cpl_y, cpl_rot):
    print(f"=== {ref} ({lcsc}) CPL=({cpl_x}, {cpl_y}) rot={cpl_rot} ===")
    fp = fp_map[ref]
    print("  KiCad pads (Y-upward, matching CPL):")
    for p in fp.Pads():
        q = p.GetPosition()
        sz = p.GetSize()
        print(f"    Pad {p.GetNumber():>3s}: ({pcbnew.ToMM(q.x):7.3f}, {-pcbnew.ToMM(q.y):7.3f}) sz=({pcbnew.ToMM(sz.x):.2f}x{pcbnew.ToMM(sz.y):.2f}) net={p.GetNetname()}")
    d = json.load(open(os.path.join(EDA_CACHE, lcsc + ".json"), encoding="utf-8"))["result"]
    pkg = d["packageDetail"]
    ds = pkg["dataStr"]
    hx, hy = float(ds["head"]["x"]), float(ds["head"]["y"])
    print(f"  EasyEDA title={pkg['title']} (rot={cpl_rot}):")
    r = math.radians(cpl_rot); cs, sn = math.cos(r), math.sin(r)
    for s in ds["shape"]:
        if s.startswith("PAD~"):
            a = s.split("~")
            ex = (float(a[2]) - hx) * 0.254
            ey = -(float(a[3]) - hy) * 0.254
            rx, ry = ex * cs - ey * sn, ex * sn + ey * cs
            wx, wy = cpl_x + rx, cpl_y + ry
            w, h = float(a[4]) * 0.254, float(a[5]) * 0.254
            print(f"    EDA Pad {a[8]:>3s}: local=({ex:+6.3f},{ey:+6.3f}) -> world=({wx:7.3f}, {wy:7.3f}) sz=({w:.2f}x{h:.2f})")
    # Also check EasyEDA symbol pins if present to see internal connections
    sym = d.get("dataStr", {})
    if isinstance(sym, dict) and "shape" in sym:
        pins = [s for s in sym["shape"] if s.startswith("P~")]
        print(f"  EasyEDA symbol pins ({len(pins)}):")
        for p in pins:
            parts = p.split("^^")
            head = parts[0].split("~")
            print(f"    sym pin: num={head[3] if len(head)>3 else '?'} raw={parts[0][:60]}")

inspect("SW1", "C318884", 79.9, -4.4, 0.0)
inspect("U10", "C58069", 18.46, -4.4, 180.0)
inspect("Q1", "C145537", 17.65, -58.636, 0.0)
inspect("Q2", "C145537", 23.95, -56.764, 180.0)
inspect("Q7", "C145537", 11.9, -67.036, 0.0)
inspect("D1", "C19077584", 22.7, -38.8, 90.0)
inspect("D3", "C18199176", 44.3, -16.05, 180.0)
inspect("D7", "C7502715", 35.6, -32.7, 0.0)
inspect("D8", "C7502715", 40.7, -30.4, 180.0)
inspect("D9", "C7502715", 48.0, -32.4, 0.0)
inspect("D10", "C19077410", 16.2, -66.9, 90.0)
inspect("U6", "C2878225", 31.4, -14.0, 90.0)
