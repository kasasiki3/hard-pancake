import sys
import math
import os
import pcbnew

PCB_PATH = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\kicad\pancake.kicad_pcb"
board = pcbnew.LoadBoard(PCB_PATH)

def mm(val):
    return pcbnew.ToMM(val)

print("=== 1. BOARD OUTLINE (Edge.Cuts) ===")
bbox = board.GetBoardEdgesBoundingBox()
print(f"BBox: x=[{mm(bbox.GetLeft()):.3f}, {mm(bbox.GetRight()):.3f}] (W={mm(bbox.GetWidth()):.3f}mm), "
      f"y=[{mm(bbox.GetTop()):.3f}, {mm(bbox.GetBottom()):.3f}] (H={mm(bbox.GetHeight()):.3f}mm)")

print("\n=== 2. FOOTPRINTS (THT / Mounting / Connectors / Tall / TP) ===")
fps = list(board.GetFootprints())
print(f"Total footprints: {len(fps)}")

tht_fps = []
tp_fps = []
mh_fps = []
all_pads = []

for fp in sorted(fps, key=lambda f: f.GetReference()):
    ref = fp.GetReference()
    val = fp.GetValue()
    fpid = str(fp.GetFPID().GetLibItemName())
    pos = fp.GetPosition()
    rot = fp.GetOrientationDegrees()
    layer = board.GetLayerName(fp.GetLayer())
    
    has_tht = False
    has_npth = False
    pad_info = []
    for p in fp.Pads():
        attr = p.GetAttribute()
        ppos = p.GetPosition()
        dsz = p.GetDrillSize()
        psz = p.GetSize()
        net = p.GetNetname()
        pnum = p.GetNumber()
        if attr == pcbnew.PAD_ATTRIB_PTH:
            has_tht = True
        elif attr == pcbnew.PAD_ATTRIB_NPTH:
            has_npth = True
        pad_info.append((pnum, attr, mm(ppos.x), mm(ppos.y), mm(dsz.x), mm(dsz.y), mm(psz.x), mm(psz.y), net, p.GetLocalZoneConnection()))
        all_pads.append((ref, p))
    
    if layer != "F.Cu":
        print(f"  [BACK LAYER FP] {ref} ({val}) fp={fpid} layer={layer} pos=({mm(pos.x):.2f},{mm(pos.y):.2f}) rot={rot:.1f}")
    if ref.startswith("TP"):
        tp_fps.append((ref, val, fpid, layer, mm(pos.x), mm(pos.y), rot, pad_info))
    if ref.startswith("H") or has_npth:
        mh_fps.append((ref, val, fpid, layer, mm(pos.x), mm(pos.y), rot, pad_info))
    if has_tht or has_npth or ref.startswith(("J", "JP", "SW", "H")):
        tht_fps.append((ref, val, fpid, layer, mm(pos.x), mm(pos.y), rot, pad_info))

print("\n--- Mounting Holes / NPTH ---")
for ref, val, fpid, layer, x, y, rot, pads in mh_fps:
    print(f"{ref:5s} val={val:15s} fp={fpid:35s} pos=({x:6.2f},{y:6.2f}) rot={rot:5.1f}")
    for p in pads:
        if p[1] == pcbnew.PAD_ATTRIB_NPTH:
            print(f"    NPTH pad {p[0]}: pos=({p[2]:.2f},{p[3]:.2f}) drill={p[4]:.2f}x{p[5]:.2f} pad={p[6]:.2f}x{p[7]:.2f}")

print("\n--- THT / Connectors / Switches / Jumpers ---")
zc_map = {
    pcbnew.ZONE_CONNECTION_INHERITED: "INHERITED",
    pcbnew.ZONE_CONNECTION_NONE: "NONE",
    pcbnew.ZONE_CONNECTION_THERMAL: "THERMAL",
    pcbnew.ZONE_CONNECTION_FULL: "FULL",
    pcbnew.ZONE_CONNECTION_THT_THERMAL: "THT_THERMAL",
}
for ref, val, fpid, layer, x, y, rot, pads in tht_fps:
    if ref.startswith("H"):
        continue
    print(f"{ref:5s} val={val:20s} fp={fpid:40s} pos=({x:6.2f},{y:6.2f}) rot={rot:5.1f} layer={layer}")
    for p in pads:
        tstr = {pcbnew.PAD_ATTRIB_PTH:"PTH", pcbnew.PAD_ATTRIB_NPTH:"NPTH", pcbnew.PAD_ATTRIB_SMD:"SMD"}.get(p[1], str(p[1]))
        zc = zc_map.get(p[9], str(p[9]))
        print(f"    pad {p[0]:3s} [{tstr:4s}] pos=({p[2]:6.2f},{p[3]:6.2f}) drill={p[4]:.2f}x{p[5]:.2f} size={p[6]:.2f}x{p[7]:.2f} zc={zc:10s} net={p[8]}")

print("\n--- Test Points ---")
for ref, val, fpid, layer, x, y, rot, pads in tp_fps:
    p = pads[0] if pads else None
    pstr = f"pos=({p[2]:6.2f},{p[3]:6.2f}) size={p[6]:.2f}x{p[7]:.2f} drill={p[4]:.2f} net={p[8]}" if p else ""
    print(f"{ref:5s} val={val:12s} layer={layer:4s} {pstr}")
