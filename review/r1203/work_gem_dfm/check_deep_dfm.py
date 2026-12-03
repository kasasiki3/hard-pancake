import math, os, re, csv, zipfile
import pcbnew

ROOT = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ"
PCB = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
ZIP_PATH = os.path.join(ROOT, "kicad", "production", "pancake_gerber.zip")
PROD = os.path.join(ROOT, "kicad", "production")

b = pcbnew.LoadBoard(PCB)
fp_map = {fp.GetReference(): fp for fp in b.GetFootprints()}

# --- Polygon helpers (exact 2D convex polygon distance) ---
def rot_rect(cx, cy, w, h, deg):
    # KiCad: Y downward, CCW positive => x' = x*cos + y*sin, y' = -x*sin + y*cos
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    hw, hh = w / 2.0, h / 2.0
    pts = [(-hw, -hh), (hw, -hh), (hw, hh), (-hw, hh)]
    return [(cx + x * c + y * s, cy - x * s + y * c) for x, y in pts]

def seg_pt_dist(px, py, ax, ay, bx, by):
    vx, vy = bx - ax, by - ay
    wx, wy = px - ax, py - ay
    l2 = vx * vx + vy * vy
    if l2 == 0:
        return math.hypot(px - ax, py - ay)
    t = max(0.0, min(1.0, (wx * vx + wy * vy) / l2))
    return math.hypot(px - (ax + t * vx), py - (ay + t * vy))

def pt_in_poly(px, py, poly):
    # winding / ray casting
    inside = False
    n = len(poly)
    for i in range(n):
        x1, y1 = poly[i]
        x2, y2 = poly[(i + 1) % n]
        if ((y1 > py) != (y2 > py)) and (px < (x2 - x1) * (py - y1) / (y2 - y1 + 1e-15) + x1):
            inside = not inside
    return inside

def seg_intersect(a, b, c, d):
    def ccw(p1, p2, p3):
        return (p3[1] - p1[1]) * (p2[0] - p1[0]) > (p2[1] - p1[1]) * (p3[0] - p1[0])
    return (ccw(a, c, d) != ccw(b, c, d)) and (ccw(a, b, c) != ccw(a, b, d))

def poly_dist(p1, p2):
    # Check intersection / containment
    for x, y in p1:
        if pt_in_poly(x, y, p2):
            return -1.0
    for x, y in p2:
        if pt_in_poly(x, y, p1):
            return -1.0
    for i in range(len(p1)):
        a, b_ = p1[i], p1[(i + 1) % len(p1)]
        for j in range(len(p2)):
            c, d = p2[j], p2[(j + 1) % len(p2)]
            if seg_intersect(a, b_, c, d):
                return -1.0
    dmin = 1e9
    for x, y in p1:
        for j in range(len(p2)):
            c, d = p2[j], p2[(j + 1) % len(p2)]
            dmin = min(dmin, seg_pt_dist(x, y, c[0], c[1], d[0], d[1]))
    for x, y in p2:
        for i in range(len(p1)):
            a, b_ = p1[i], p1[(i + 1) % len(p1)]
            dmin = min(dmin, seg_pt_dist(x, y, a[0], a[1], b_[0], b_[1]))
    return dmin

def pad_poly(pad):
    pos = pad.GetPosition()
    cx, cy = pcbnew.ToMM(pos.x), pcbnew.ToMM(pos.y)
    sz = pad.GetSize()
    w, h = pcbnew.ToMM(sz.x), pcbnew.ToMM(sz.y)
    deg = pad.GetOrientationDegrees()
    return rot_rect(cx, cy, w, h, deg)

def exact_pad_dist(fp1, fp2):
    dmin = 1e9
    pair = None
    for p1 in fp1.Pads():
        if not p1.GetLayerSet().Contains(pcbnew.F_Cu):
            continue
        poly1 = pad_poly(p1)
        for p2 in fp2.Pads():
            if not p2.GetLayerSet().Contains(pcbnew.F_Cu):
                continue
            poly2 = pad_poly(p2)
            d = poly_dist(poly1, poly2)
            if d < dmin:
                dmin = d
                pair = (p1.GetNumber(), p1.GetNetname(), p2.GetNumber(), p2.GetNetname())
    return dmin, pair

print("=== 1. EXACT BODY & PAD CLEARANCE FOR 6 COURTYARD OVERLAPS ===")
# Real physical dimensions (nominal and max tolerance from datasheets)
# 0603 (UNI-ROYAL 0603WAF): 1.60x0.80mm (max 1.70x0.90mm)
# SOD-123FL (RB160M-30): body 2.7x1.8mm, with leads 3.7x1.8mm
# C1 (HHXF630ARA820MJA0G): base plate 10.3x10.3mm (max 10.5x10.5mm), cylinder dia 10.0mm
body_nom = {
    "R44": (1.60, 0.80), "R45": (1.60, 0.80), "R46": (1.60, 0.80),
    "R47": (1.60, 0.80), "R48": (1.60, 0.80), "R49": (1.60, 0.80),
    "D7": (3.70, 1.80), "D8": (3.70, 1.80), "D9": (3.70, 1.80),
    "C1": (10.30, 10.30),
}
body_max = {
    "R44": (1.70, 0.90), "R45": (1.70, 0.90), "R46": (1.70, 0.90),
    "R47": (1.70, 0.90), "R48": (1.70, 0.90), "R49": (1.70, 0.90),
    "D7": (3.90, 1.90), "D8": (3.90, 1.90), "D9": (3.90, 1.90),
    "C1": (10.50, 10.50),
}

pairs = [("R46", "D9"), ("R46", "R49"), ("R46", "R47"), ("R45", "C1"), ("R44", "D7"), ("D9", "R49")]
for r1, r2 in pairs:
    f1, f2 = fp_map[r1], fp_map[r2]
    p1, p2 = f1.GetPosition(), f2.GetPosition()
    x1, y1, a1 = pcbnew.ToMM(p1.x), pcbnew.ToMM(p1.y), f1.GetOrientationDegrees()
    x2, y2, a2 = pcbnew.ToMM(p2.x), pcbnew.ToMM(p2.y), f2.GetOrientationDegrees()
    d_nom = poly_dist(rot_rect(x1, y1, *body_nom[r1], a1), rot_rect(x2, y2, *body_nom[r2], a2))
    d_max = poly_dist(rot_rect(x1, y1, *body_max[r1], a1), rot_rect(x2, y2, *body_max[r2], a2))
    d_pad, pp = exact_pad_dist(f1, f2)
    print(f"  {r1}({x1:.2f},{y1:.2f},{a1:5.1f}°) <-> {r2}({x2:.2f},{y2:.2f},{a2:5.1f}°): body_nom={d_nom:+.3f}mm, body_max={d_max:+.3f}mm, pad_gap={d_pad:+.3f}mm {pp}")

# Check C1 cylinder vs R45 specifically
f_r45, f_c1 = fp_map["R45"], fp_map["C1"]
r45_poly = rot_rect(pcbnew.ToMM(f_r45.GetPosition().x), pcbnew.ToMM(f_r45.GetPosition().y), 1.6, 0.8, f_r45.GetOrientationDegrees())
c1x, c1y = pcbnew.ToMM(f_c1.GetPosition().x), pcbnew.ToMM(f_c1.GetPosition().y)
d_cyl = min(math.hypot(x - c1x, y - c1y) for x, y in r45_poly) - 5.0
print(f"  R45 body vs C1 cylinder(R=5.0mm) dist: {d_cyl:+.3f}mm")

# Check ALL JLC-assembled component pairs for tight pad-to-pad clearance (<0.30mm)
print("\n=== 2. ALL JLC COMPONENT PAIRS WITH PAD-TO-PAD GAP < 0.30mm ===")
jlc_refs = set()
with open(os.path.join(PROD, "pancake_cpl_jlc.csv"), encoding="utf-8-sig") as f:
    for r in csv.DictReader(f):
        jlc_refs.add(r["Designator"])
jlc_list = sorted(jlc_refs)
tight = []
for i in range(len(jlc_list)):
    f1 = fp_map[jlc_list[i]]
    bb1 = f1.GetBoundingBox()
    for j in range(i + 1, len(jlc_list)):
        f2 = fp_map[jlc_list[j]]
        bb2 = f2.GetBoundingBox()
        # quick reject
        if (pcbnew.ToMM(bb1.GetRight()) + 0.5 < pcbnew.ToMM(bb2.GetLeft()) or
            pcbnew.ToMM(bb2.GetRight()) + 0.5 < pcbnew.ToMM(bb1.GetLeft()) or
            pcbnew.ToMM(bb1.GetBottom()) + 0.5 < pcbnew.ToMM(bb2.GetTop()) or
            pcbnew.ToMM(bb2.GetBottom()) + 0.5 < pcbnew.ToMM(bb1.GetTop())):
            continue
        d, pp = exact_pad_dist(f1, f2)
        if d < 0.30:
            tight.append((d, jlc_list[i], jlc_list[j], pp))
tight.sort()
print(f"Found {len(tight)} pairs with pad gap < 0.30mm:")
for d, r1, r2, pp in tight[:20]:
    same_net = "SAME_NET" if pp[1] == pp[3] else "DIFF_NET"
    print(f"  gap={d:.3f}mm  {r1}.{pp[0]}({pp[1]}) <-> {r2}.{pp[2]}({pp[3]}) [{same_net}]")

print("\n=== 3. J1 (XT60PW-M) PADS & SLOTS DETAIL ===")
j1 = fp_map["J1"]
for p in j1.Pads():
    pos = p.GetPosition()
    sz = p.GetSize()
    dr = p.GetDrillSize()
    print(f"  Pad '{p.GetNumber()}' attr={p.GetAttribute()} shape={p.GetShape()} pos=({pcbnew.ToMM(pos.x):.3f},{pcbnew.ToMM(pos.y):.3f}) sz=({pcbnew.ToMM(sz.x):.3f}x{pcbnew.ToMM(sz.y):.3f}) drill=({pcbnew.ToMM(dr.x):.3f}x{pcbnew.ToMM(dr.y):.3f}) rot={p.GetOrientationDegrees()} net={p.GetNetname()}")

print("\n=== 4. U2 (DRV8323RH) THERMAL PAD & 25 VIAS MASK/PASTE CHECK ===")
u2 = fp_map["U2"]
ep_pads = [p for p in u2.Pads() if p.GetNumber() == "49"]
print(f"U2 Pad 49 count: {len(ep_pads)}")
for idx, p in enumerate(ep_pads):
    ls = p.GetLayerSet()
    sz = p.GetSize(); dr = p.GetDrillSize(); pos = p.GetPosition()
    if idx < 5 or p.GetAttribute() != pcbnew.PAD_ATTRIB_PTH:
        print(f"  [{idx}] attr={p.GetAttribute()} pos=({pcbnew.ToMM(pos.x):.2f},{pcbnew.ToMM(pos.y):.2f}) sz=({pcbnew.ToMM(sz.x):.2f}x{pcbnew.ToMM(sz.y):.2f}) drl=({pcbnew.ToMM(dr.x):.2f}) F.Mask={ls.Contains(pcbnew.F_Mask)} B.Mask={ls.Contains(pcbnew.B_Mask)} F.Paste={ls.Contains(pcbnew.F_Paste)}")
bmask_open_u2 = sum(1 for p in ep_pads if p.GetLayerSet().Contains(pcbnew.B_Mask))
fmask_open_u2 = sum(1 for p in ep_pads if p.GetLayerSet().Contains(pcbnew.F_Mask))
fpaste_u2 = sum(1 for p in ep_pads if p.GetLayerSet().Contains(pcbnew.F_Paste))
print(f"  Summary Pad 49: F.Mask={fmask_open_u2}, B.Mask={bmask_open_u2}, F.Paste={fpaste_u2}")

# Check B_Mask gerber around U2 (44.05, -24.05) +- 3mm
with zipfile.ZipFile(ZIP_PATH, "r") as z:
    bmask = z.read("pancake-B_Mask.gbs").decode("utf-8", errors="replace")
    hits = []
    for m in re.finditer(r"X(-?\d+)Y(-?\d+)D03\*", bmask):
        gx, gy = int(m.group(1))/1e6, int(m.group(2))/1e6
        if 41.0 <= gx <= 47.0 and -27.0 <= gy <= -21.0:
            hits.append((gx, gy))
    print(f"  B_Mask gerber flashes near U2 (44.05, -24.05): {len(hits)}")
