import os, csv, math, re
import pcbnew

ROOT = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ"
PCB = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
PROD = os.path.join(ROOT, "kicad", "production")

b = pcbnew.LoadBoard(PCB)

print("=== 1. VIAS CLOSEST TO F.Paste PADS (center < 0.35mm from pad edge) ===")
vias = []
for t in b.GetTracks():
    if isinstance(t, pcbnew.PCB_VIA):
        p = t.GetPosition()
        vias.append((pcbnew.ToMM(p.x), pcbnew.ToMM(p.y), pcbnew.ToMM(t.GetWidth(pcbnew.F_Cu))/2.0, pcbnew.ToMM(t.GetDrillValue())/2.0, t.GetNetname()))

close_vias = []
for fp in b.GetFootprints():
    ref = fp.GetReference()
    for pad in fp.Pads():
        if not pad.GetLayerSet().Contains(pcbnew.F_Paste):
            continue
        poly = pcbnew.SHAPE_POLY_SET()
        pad.TransformShapeToPolygon(poly, pcbnew.F_Cu, 0, pcbnew.ERROR_INSIDE)
        bb = pad.GetBoundingBox()
        bx0, by0 = pcbnew.ToMM(bb.GetLeft()), pcbnew.ToMM(bb.GetTop())
        bx1, by1 = pcbnew.ToMM(bb.GetRight()), pcbnew.ToMM(bb.GetBottom())
        for vx, vy, vr, vdr, vnet in vias:
            if vx + 0.6 < bx0 or vx - 0.6 > bx1 or vy + 0.6 < by0 or vy - 0.6 > by1:
                continue
            pt = pcbnew.VECTOR2I(pcbnew.FromMM(vx), pcbnew.FromMM(vy))
            d = 0.0 if poly.Contains(pt) else pcbnew.ToMM(poly.Distance(pt))
            if d < 0.35:
                close_vias.append((d, d - vr, d - vdr, ref, pad.GetNumber(), vx, vy, vr*2, vdr*2, vnet, pad.GetNetname()))

close_vias.sort()
print(f"Count (center < 0.35mm from pad edge): {len(close_vias)}")
for x in close_vias:
    print(f"  center_d={x[0]:.3f}mm ring_gap={x[1]:.3f}mm drill_gap={x[2]:.3f}mm  {x[3]}.{x[4]} via=({x[5]:.2f},{x[6]:.2f},dia={x[7]:.2f}/drl={x[8]:.2f}) via_net={x[9]} pad_net={x[10]}")

print("\n=== 2. TRACKS & VIAS & ZONES EDGE CLEARANCE (< 0.40mm from [0..92]x[0..73]) ===")
W, H = 92.0, 73.0
edge_vias = []
for vx, vy, vr, vdr, vnet in vias:
    d = min(vx - vr, W - (vx + vr), vy - vr, H - (vy + vr))
    if d < 0.40:
        edge_vias.append((d, vx, vy, vr*2, vnet))
edge_vias.sort()
print(f"Vias with copper < 0.40mm from edge: {len(edge_vias)}")
for e in edge_vias[:10]:
    print(f"  edge_d={e[0]:.3f}mm via=({e[1]:.2f},{e[2]:.2f},dia={e[3]:.2f}) net={e[4]}")

edge_tracks = []
for t in b.GetTracks():
    if isinstance(t, pcbnew.PCB_VIA):
        continue
    hw = pcbnew.ToMM(t.GetWidth()) / 2.0
    p1, p2 = t.GetStart(), t.GetEnd()
    x1, y1 = pcbnew.ToMM(p1.x), pcbnew.ToMM(p1.y)
    x2, y2 = pcbnew.ToMM(p2.x), pcbnew.ToMM(p2.y)
    d = min(min(x1, x2) - hw, W - (max(x1, x2) + hw), min(y1, y2) - hw, H - (max(y1, y2) + hw))
    if d < 0.40:
        edge_tracks.append((d, b.GetLayerName(t.GetLayer()), x1, y1, x2, y2, hw*2, t.GetNetname()))
edge_tracks.sort()
print(f"Tracks with copper < 0.40mm from edge: {len(edge_tracks)}")
for e in edge_tracks[:10]:
    print(f"  edge_d={e[0]:.3f}mm [{e[1]}] ({e[2]:.2f},{e[3]:.2f})-({e[4]:.2f},{e[5]:.2f}) w={e[6]:.2f} net={e[7]}")

edge_zones = []
for z in b.Zones():
    if z.GetIsRuleArea():
        continue
    # Check filled polygons bbox
    for lay in z.GetLayerSet().CuStack():
        polys = z.GetFilledPolysList(lay)
        if polys and polys.OutlineCount() > 0:
            bb = polys.BBox()
            d = min(pcbnew.ToMM(bb.GetLeft()), W - pcbnew.ToMM(bb.GetRight()),
                    pcbnew.ToMM(bb.GetTop()), H - pcbnew.ToMM(bb.GetBottom()))
            if d < 0.40:
                edge_zones.append((d, b.GetLayerName(lay), z.GetNetname()))
edge_zones.sort()
print(f"Zones with filled copper < 0.40mm from edge: {len(edge_zones)}")
for e in edge_zones[:10]:
    print(f"  edge_d={e[0]:.3f}mm [{e[1]}] net={e[2]}")

print("\n=== 3. BOM.MD vs PANCAKE_BOM_JLC.CSV QTY-BY-QTY MATCH ===")
jlc_rows = list(csv.DictReader(open(os.path.join(PROD, "pancake_bom_jlc.csv"), encoding="utf-8-sig")))
csv_qtys = sorted((len([x for x in r["Designator"].split(",") if x.strip()]), r["Comment"], r["Footprint"], r["LCSC Part #"]) for r in jlc_rows)
bom_md = open(os.path.join(ROOT, "BOM.md"), encoding="utf-8").read()
jlc_sec = bom_md.split("## 手はんだ")[0]
md_qtys = []
for ln in jlc_sec.splitlines():
    if ln.startswith("|") and not ln.startswith("| 部品") and not ln.startswith("|---"):
        cols = [c.strip() for c in ln.strip().strip("|").split("|")]
        if len(cols) >= 2 and cols[1].isdigit():
            md_qtys.append((int(cols[1]), cols[0]))
md_qtys.sort()
print(f"CSV qty multiset == BOM.md qty multiset? {[x[0] for x in csv_qtys] == [x[0] for x in md_qtys]}")
if [x[0] for x in csv_qtys] != [x[0] for x in md_qtys]:
    print("CSV:", [x[0] for x in csv_qtys])
    print("MD :", [x[0] for x in md_qtys])

print("\n=== 4. CHECK 45-DEGREE ROTATED PARTS IN CPL (R45, R48) ===")
# Verify R45 (225 deg) and R48 (315 deg) are standard 0603 resistors (symmetric 180 deg)
fp_map = {fp.GetReference(): fp for fp in b.GetFootprints()}
for ref in ["R45", "R48"]:
    fp = fp_map[ref]
    print(f"  {ref}: val={fp.GetValue()} rot={fp.GetOrientationDegrees()} pos=({pcbnew.ToMM(fp.GetPosition().x):.3f}, {pcbnew.ToMM(fp.GetPosition().y):.3f})")
