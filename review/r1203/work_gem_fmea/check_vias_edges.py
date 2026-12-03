import pcbnew
import math

pcb_path = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\kicad\pancake.kicad_pcb"
board = pcbnew.LoadBoard(pcb_path)
mm = pcbnew.ToMM

# 1. Count vias within 0.35mm of SMD pads (edge-to-edge or center-to-edge)
vias = [t for t in board.GetTracks() if isinstance(t, pcbnew.PCB_VIA)]
smd_pads = []
for fp in board.GetFootprints():
    ref = fp.GetReference()
    for p in fp.Pads():
        if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD:
            smd_pads.append((ref, p))

near_035 = 0
in_pad = []
for v in vias:
    vp = v.GetPosition()
    min_d = 999.0
    hit_ref = None
    for ref, p in smd_pads:
        # approximate distance using pad bbox
        bb = p.GetBoundingBox()
        dx = max(mm(bb.GetLeft()) - mm(vp.x), 0.0, mm(vp.x) - mm(bb.GetRight()))
        dy = max(mm(bb.GetTop()) - mm(vp.y), 0.0, mm(vp.y) - mm(bb.GetBottom()))
        d = math.hypot(dx, dy)
        if d < min_d:
            min_d = d
            hit_ref = f"{ref}.{p.GetName()}"
    if min_d < 0.001:
        in_pad.append((hit_ref, mm(vp.x), mm(vp.y)))
    if min_d <= 0.35:
        near_035 += 1

print(f"Total vias: {len(vias)}")
print(f"Vias with center inside SMD pad bbox: {len(in_pad)} -> {in_pad[:10]}")
print(f"Vias with center within 0.35mm of SMD pad bbox: {near_035}")

# 2. U2 thermal vias (inside U2 footprint pads/vias)
u2 = board.FindFootprintByReference("U2")
u2_th_pads = [p for p in u2.Pads() if p.GetAttribute() == pcbnew.PAD_ATTRIB_PTH]
print(f"U2 PTH thermal vias in footprint: {len(u2_th_pads)}")

# 3. C41 and J5/J6 edge clearance
edge = board.GetBoardEdgesBoundingBox()
x0, y0, x1, y1 = mm(edge.GetLeft()), mm(edge.GetTop()), mm(edge.GetRight()), mm(edge.GetBottom())
print(f"Board edges: x=[{x0:.2f}, {x1:.2f}], y=[{y0:.2f}, {y1:.2f}]")
for ref in ["C41", "J5", "J6", "U10"]:
    fp = board.FindFootprintByReference(ref)
    min_edge = 999.0
    for p in fp.Pads():
        bb = p.GetBoundingBox()
        d = min(mm(bb.GetLeft())-x0, x1-mm(bb.GetRight()), mm(bb.GetTop())-y0, y1-mm(bb.GetBottom()))
        if d < min_edge:
            min_edge = d
    print(f"  {ref} min pad-to-edge: {min_edge:.3f} mm")
