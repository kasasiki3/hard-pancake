import math
import pcbnew

PCB_PATH = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\kicad\pancake.kicad_pcb"
board = pcbnew.LoadBoard(PCB_PATH)

def mm(val):
    return pcbnew.ToMM(val)

def box_mm(b):
    return (mm(b.GetLeft()), mm(b.GetTop()), mm(b.GetRight()), mm(b.GetBottom()))

def box_dist(b1, b2):
    dx = max(0.0, b1[0] - b2[2], b2[0] - b1[2])
    dy = max(0.0, b1[1] - b2[3], b2[1] - b1[3])
    return math.hypot(dx, dy)

fps = {fp.GetReference(): fp for fp in board.GetFootprints()}

print("=== 1. SW1 GEOMETRY DETAIL ===")
sw1 = fps["SW1"]
for g in sw1.GraphicalItems():
    lay = board.GetLayerName(g.GetLayer())
    if lay in ("F.Fab", "F.Silkscreen", "F.Courtyard"):
        bb = box_mm(g.GetBoundingBox())
        tname = type(g).__name__
        txt = g.GetText() if hasattr(g, "GetText") else ""
        print(f"  [{lay:12s}] {tname:12s} {txt:10s} bbox=({bb[0]:.2f},{bb[1]:.2f})-({bb[2]:.2f},{bb[3]:.2f})")

print("\n=== 2. R44-R49, D7-D9, C1 REAL PHYSICAL CLEARANCE ===")
# Real component max dimensions from datasheets:
# 0603 resistor (UNI-ROYAL 0603WAF): L=1.60+-0.10 (max 1.70), W=0.80+-0.10 (max 0.90)
# RB160M-30 (SOD-123 / 宏嘉诚): body L=2.70 (total with leads 3.70), W=1.60 (max 1.80)
# HHXF630ARA820MJA0G (Chemi-Con 10x10.5): base plate 10.3x10.3 max (10.55?), can dia 10.0+-0.5 (max 10.5)
for ref in ["R44", "R45", "R46", "R47", "R48", "R49", "D7", "D8", "D9", "C1"]:
    fp = fps[ref]
    x, y = mm(fp.GetPosition().x), mm(fp.GetPosition().y)
    rot = fp.GetOrientationDegrees()
    print(f"  {ref:4s} ({fp.GetValue():10s}) pos=({x:6.2f},{y:6.2f}) rot={rot:6.1f} fp={fp.GetFPID().GetLibItemName()}")
    for p in fp.Pads():
        px, py = mm(p.GetPosition().x), mm(p.GetPosition().y)
        sx, sy = mm(p.GetSize().x), mm(p.GetSize().y)
        bb = box_mm(p.GetBoundingBox())
        print(f"      pad {p.GetNumber()}: ({px:.3f},{py:.3f}) sz={sx:.3f}x{sy:.3f} bb=({bb[0]:.3f},{bb[1]:.3f})-({bb[2]:.3f},{bb[3]:.3f}) net={p.GetNetname()}")

print("\n=== 3. ALL SILK TEXT OVERLAPS WITH PADS / HOLES ===")
# Collect all F.Mask / B.Mask pad boxes
f_pads = []
b_pads = []
for ref, fp in fps.items():
    for p in fp.Pads():
        bb = box_mm(p.GetBoundingBox())
        if p.IsOnLayer(pcbnew.F_Mask) or p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
            f_pads.append((ref, p.GetNumber(), bb))
        if p.IsOnLayer(pcbnew.B_Mask) or p.GetAttribute() in (pcbnew.PAD_ATTRIB_PTH, pcbnew.PAD_ATTRIB_NPTH):
            b_pads.append((ref, p.GetNumber(), bb))

texts = []
for d in board.GetDrawings():
    if isinstance(d, pcbnew.PCB_TEXT):
        lay = board.GetLayerName(d.GetLayer())
        if "Silk" in lay:
            texts.append((lay, "BOARD", d.GetText(), box_mm(d.GetBoundingBox())))
for ref, fp in sorted(fps.items()):
    for item in [fp.Reference(), fp.Value()] + list(fp.GraphicalItems()):
        if isinstance(item, (pcbnew.PCB_FIELD, pcbnew.PCB_TEXT)) and item.IsVisible():
            lay = board.GetLayerName(item.GetLayer())
            if "Silk" in lay:
                texts.append((lay, ref, item.GetText(), box_mm(item.GetBoundingBox())))

for lay, owner, txt, tbb in texts:
    plist = f_pads if lay == "F.Silkscreen" else b_pads
    for pref, pnum, pbb in plist:
        if box_dist(tbb, pbb) == 0.0:
            print(f"  TEXT-ON-PAD [{lay}]: {owner} '{txt}' <-> {pref}.{pnum}")

print("\n=== 4. POLARITY / PIN-1 SILKSCREEN CHECK ===")
pol_refs = ["C1","C2","C3","D1","D2","D3","D4","D5","D6","D7","D8","D9","D10","U1","U2","U3","U4","U5","U6","U7","U8","U9","U10","Q1","Q2","Q3","Q4","Q5","Q6","Q7","J1","J5","J6","J7","J8","J9"]
for ref in pol_refs:
    fp = fps[ref]
    silk_items = [g for g in fp.GraphicalItems() if board.GetLayerName(g.GetLayer()) == "F.Silkscreen"]
    print(f"  {ref:4s} ({fp.GetValue():16s}): {len(silk_items):2d} F.Silk items")

print("\n=== 5. COMPONENT DISTANCE TO BOARD EDGE (0..92, 0..73) ===")
edge_near = []
for ref, fp in sorted(fps.items()):
    if ref.startswith(("H", "TP")): continue
    # check pad bbox
    xs, ys = [], []
    for p in fp.Pads():
        bb = box_mm(p.GetBoundingBox())
        xs.extend([bb[0], bb[2]])
        ys.extend([bb[1], bb[3]])
    if not xs: continue
    d_left = min(xs)
    d_right = 92.0 - max(xs)
    d_top = min(ys)
    d_bot = 73.0 - max(ys)
    dmin = min(d_left, d_right, d_top, d_bot)
    if dmin < 2.0:
        edge_near.append((dmin, ref, fp.GetValue(), d_left, d_right, d_top, d_bot))
edge_near.sort()
for dmin, ref, val, dl, dr, dt, db in edge_near:
    print(f"  min={dmin:5.2f}mm : {ref:4s} ({val:16s}) L={dl:5.2f} R={dr:5.2f} T={dt:5.2f} B={db:5.2f}")

print("\n=== 6. VIA TENTING CHECK (S-EXPR OR PCBNEW) ===")
# Check board design settings for solder mask / tenting
ds = board.GetDesignSettings()
print(f"  SolderMaskExpansion: {mm(ds.m_SolderMaskExpansion):.3f}mm")
# Check sample vias on B.Cu
v_tented = 0
v_open = 0
for t in board.GetTracks():
    if isinstance(t, pcbnew.PCB_VIA):
        if t.IsOnLayer(pcbnew.B_Mask):
            v_open += 1
        else:
            v_tented += 1
print(f"  Vias B_Mask: open={v_open}, tented(not on B_Mask)={v_tented}")

print("\n=== 7. U2 NEARBY GND PADS FOR OSCILLOSCOPE PROBE ===")
u2 = fps["U2"]
ux, uy = mm(u2.GetPosition().x), mm(u2.GetPosition().y)
print(f"  U2 center: ({ux:.2f}, {uy:.2f})")
gnd_pads = []
for ref, fp in fps.items():
    if ref == "U2": continue
    if board.GetLayerName(fp.GetLayer()) != "F.Cu": continue
    for p in fp.Pads():
        if p.GetNetname() == "GND":
            px, py = mm(p.GetPosition().x), mm(p.GetPosition().y)
            d = math.hypot(px - ux, py - uy)
            gnd_pads.append((d, ref, p.GetNumber(), px, py, mm(p.GetSize().x), mm(p.GetSize().y)))
gnd_pads.sort()
for d, ref, pnum, px, py, sx, sy in gnd_pads[:10]:
    print(f"    {d:5.2f}mm : {ref}.{pnum} ({px:.2f},{py:.2f}) sz={sx:.2f}x{sy:.2f}")
