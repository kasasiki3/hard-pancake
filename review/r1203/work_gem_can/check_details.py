import pcbnew
import math
import sys

sys.stdout.reconfigure(encoding='utf-8')

board = pcbnew.LoadBoard(r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\kicad\pancake.kicad_pcb")

# 1. Check J8/J9 shield pads clearance to nearest copper (especially GND_ISO vs GND)
print("=== J8/J9 シールドパッドと近傍銅・基板端 ===")
for ref in ["J8", "J9"]:
    fp = board.FindFootprintByReference(ref)
    for pad in fp.Pads():
        if pad.GetName() == "" and pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
            p = pad.GetPosition()
            px, py = pcbnew.ToMM(p.x), pcbnew.ToMM(p.y)
            print(f"  {ref} Shield PTH @ ({px:.2f}, {py:.2f}) drill={pcbnew.ToMM(pad.GetDrillSize().x):.2f} size={pcbnew.ToMM(pad.GetSize().x):.2f} net='{pad.GetNetname()}'")
            # Check which zones contain this point
            for lid, lname in [(pcbnew.F_Cu,"F.Cu"), (pcbnew.In1_Cu,"In1.Cu"), (pcbnew.In2_Cu,"In2.Cu"), (pcbnew.B_Cu,"B.Cu")]:
                znames = []
                for z in board.Zones():
                    if z.IsOnLayer(lid) and not z.GetIsRuleArea():
                        if z.HitTestFilledArea(lid, p):
                            znames.append(z.GetNetname())
                print(f"    {lname} filled zone at center: {znames}")

# 2. Check J1 (XT60) mounting tabs and proximity to board edge / copper / Q7
print("\n=== J1 (XT60) パッド・固定タブ・基板端突出 ===")
j1 = board.FindFootprintByReference("J1")
for pad in j1.Pads():
    p = pad.GetPosition()
    sz = pad.GetSize()
    dr = pad.GetDrillSize()
    print(f"  J1 Pad '{pad.GetName()}' net='{pad.GetNetname()}' @ ({pcbnew.ToMM(p.x):.2f}, {pcbnew.ToMM(p.y):.2f}) size={pcbnew.ToMM(sz.x):.2f}x{pcbnew.ToMM(sz.y):.2f} drill={pcbnew.ToMM(dr.x):.2f}x{pcbnew.ToMM(dr.y):.2f}")

# Check Fab/Silk X min of J1
xs = []
for g in j1.GraphicalItems():
    if board.GetLayerName(g.GetLayer()) == "F.Fab":
        gb = g.GetBoundingBox()
        xs.extend([pcbnew.ToMM(gb.GetLeft()), pcbnew.ToMM(gb.GetRight())])
print(f"  J1 F.Fab X range: [{min(xs):.2f}, {max(xs):.2f}] (board left edge = 0.00)")

# 3. Check J2, J3, J4 (Motor pads) distance to board bottom edge (y=73.0) and mounting holes
print("\n=== J2/J3/J4 モーター端子と基板端・他部品 ===")
for ref in ["J2", "J3", "J4"]:
    fp = board.FindFootprintByReference(ref)
    p = fp.GetPosition()
    px, py = pcbnew.ToMM(p.x), pcbnew.ToMM(p.y)
    # pad is 6x6mm -> bottom edge is py + 3.0
    print(f"  {ref} @ ({px:.2f}, {py:.2f}), pad bottom y={py+3.0:.2f} (margin to y=73.0: {73.0-(py+3.0):.2f}mm)")

# Check J2-J3, J3-J4 pitch and clearance
p2 = board.FindFootprintByReference("J2").GetPosition()
p3 = board.FindFootprintByReference("J3").GetPosition()
p4 = board.FindFootprintByReference("J4").GetPosition()
print(f"  J2-J3 center pitch: {pcbnew.ToMM(p3.x - p2.x):.2f}mm (pad gap: {pcbnew.ToMM(p3.x - p2.x)-6.0:.2f}mm)")
print(f"  J3-J4 center pitch: {pcbnew.ToMM(p4.x - p3.x):.2f}mm (pad gap: {pcbnew.ToMM(p4.x - p3.x)-6.0:.2f}mm)")

# 4. Check J5, J6, J7 distance to board edges and nearby parts
print("\n=== J5/J6/J7 と基板端・周辺部品 ===")
for ref in ["J5", "J6", "J7"]:
    fp = board.FindFootprintByReference(ref)
    p = fp.GetPosition()
    # Find nearest other footprint
    near = []
    for ofp in board.GetFootprints():
        oref = ofp.GetReference()
        if oref == ref:
            continue
        op = ofp.GetPosition()
        d = math.hypot(pcbnew.ToMM(op.x - p.x), pcbnew.ToMM(op.y - p.y))
        if d < 12.0:
            near.append((d, oref, ofp.GetValue()))
    near.sort()
    print(f"  {ref} @ ({pcbnew.ToMM(p.x):.2f}, {pcbnew.ToMM(p.y):.2f}), nearest: {near[:5]}")

# 5. Check Net-(U10-IN) (12V bus) width & resistance between J8 and J9
print("\n=== 12V バス配線 (Net-(U10-IN)) 詳細 ===")
for tr in board.GetTracks():
    if tr.GetNetname() == "Net-(U10-IN)":
        if isinstance(tr, pcbnew.PCB_VIA):
            p = tr.GetPosition()
            print(f"  Via @ ({pcbnew.ToMM(p.x):.2f},{pcbnew.ToMM(p.y):.2f})")
        else:
            s, e = tr.GetStart(), tr.GetEnd()
            print(f"  {board.GetLayerName(tr.GetLayer())} w={pcbnew.ToMM(tr.GetWidth()):.2f} ({pcbnew.ToMM(s.x):.2f},{pcbnew.ToMM(s.y):.2f})-({pcbnew.ToMM(e.x):.2f},{pcbnew.ToMM(e.y):.2f}) L={pcbnew.ToMM(tr.GetLength()):.2f}mm")

# 6. Check U10 (L78M05) GND_ISO pad thermal connection
print("\n=== U10 (L78M05) パッド・ビア接続 ===")
u10 = board.FindFootprintByReference("U10")
for pad in u10.Pads():
    p = pad.GetPosition()
    print(f"  U10.{pad.GetName()} ({pad.GetNetname()}) @ ({pcbnew.ToMM(p.x):.2f},{pcbnew.ToMM(p.y):.2f}) size={pcbnew.ToMM(pad.GetSize().x):.2f}x{pcbnew.ToMM(pad.GetSize().y):.2f}")
# Count GND_ISO vias near U10
u10_p = u10.GetPosition()
gnd_iso_vias = []
for tr in board.GetTracks():
    if isinstance(tr, pcbnew.PCB_VIA) and tr.GetNetname() == "GND_ISO":
        vp = tr.GetPosition()
        d = math.hypot(pcbnew.ToMM(vp.x - u10_p.x), pcbnew.ToMM(vp.y - u10_p.y))
        gnd_iso_vias.append((d, pcbnew.ToMM(vp.x), pcbnew.ToMM(vp.y)))
gnd_iso_vias.sort()
print(f"  GND_ISO vias total={len(gnd_iso_vias)}, nearest to U10: {[(round(d,2), round(x,2), round(y,2)) for d,x,y in gnd_iso_vias[:8]]}")

# 7. Check D6.3 (GND_ISO) distance to nearest GND_ISO via
d6 = board.FindFootprintByReference("D6")
d6_gnd = [p for p in d6.Pads() if p.GetName() == "3"][0].GetPosition()
d6_vias = sorted((math.hypot(pcbnew.ToMM(tr.GetPosition().x - d6_gnd.x), pcbnew.ToMM(tr.GetPosition().y - d6_gnd.y)),
                  pcbnew.ToMM(tr.GetPosition().x), pcbnew.ToMM(tr.GetPosition().y))
                 for tr in board.GetTracks() if isinstance(tr, pcbnew.PCB_VIA) and tr.GetNetname() == "GND_ISO")
print(f"  D6.3 (GND_ISO) nearest GND_ISO vias: {[(round(d,2), round(x,2), round(y,2)) for d,x,y in d6_vias[:5]]}")
