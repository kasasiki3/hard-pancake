import pcbnew
import math
import sys

sys.stdout.reconfigure(encoding='utf-8')

board = pcbnew.LoadBoard(r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\kicad\pancake.kicad_pcb")

refs = ["J1", "J2", "J3", "J4", "J5", "J6", "J7", "J8", "J9", "JP1", "JP2", "JP3", "JP4"]
bb = board.GetBoardEdgesBoundingBox()
print(f"Board: x=[{pcbnew.ToMM(bb.GetLeft()):.2f}, {pcbnew.ToMM(bb.GetRight()):.2f}], y=[{pcbnew.ToMM(bb.GetTop()):.2f}, {pcbnew.ToMM(bb.GetBottom()):.2f}]")

for ref in refs:
    fp = board.FindFootprintByReference(ref)
    if not fp:
        print(f"{ref}: NOT FOUND")
        continue
    pos = fp.GetPosition()
    rot = fp.GetOrientationDegrees()
    print(f"\n=== {ref} ({fp.GetValue()}) | {fp.GetFPIDAsString()} @ ({pcbnew.ToMM(pos.x):.2f}, {pcbnew.ToMM(pos.y):.2f}) rot={rot} ===")
    # Courtyard bbox
    # Pads
    pads = list(fp.Pads())
    if len(pads) > 15:
        # Motor pad with many via-pads: summarize
        by_drill = {}
        for pad in pads:
            key = (pad.GetName(), round(pcbnew.ToMM(pad.GetDrillSize().x),2), round(pcbnew.ToMM(pad.GetSize().x),2), pad.GetNetname(), pad.GetAttribute())
            by_drill[key] = by_drill.get(key, 0) + 1
        for k, cnt in sorted(by_drill.items()):
            print(f"  Pin {k[0]} x{cnt}: drill={k[1]}mm, size={k[2]}mm, net={k[3]}, attr={k[4]}")
    else:
        for pad in pads:
            p = pad.GetPosition()
            sz = pad.GetSize()
            dr = pad.GetDrillSize()
            ann = (min(pcbnew.ToMM(sz.x), pcbnew.ToMM(sz.y)) - max(pcbnew.ToMM(dr.x), pcbnew.ToMM(dr.y))) / 2.0
            print(f"  Pin {pad.GetName():>2s} | net={pad.GetNetname():<35s} | ({pcbnew.ToMM(p.x):6.2f},{pcbnew.ToMM(p.y):6.2f}) | size={pcbnew.ToMM(sz.x):.2f}x{pcbnew.ToMM(sz.y):.2f} drill={pcbnew.ToMM(dr.x):.2f}x{pcbnew.ToMM(dr.y):.2f} ring={ann:.2f} attr={pad.GetAttribute()}")

# Check J1 (XT60) polarity & orientation carefully:
# Where is the bevel/chamfer (minus side) on XT60PW-M?
j1 = board.FindFootprintByReference("J1")
print("\n=== J1 (XT60PW-M) シルク・Fab・パッド位置 ===")
for item in j1.GraphicalItems():
    if isinstance(item, pcbnew.PCB_TEXT):
        p = item.GetPosition()
        print(f"  Text '{item.GetText()}' ({board.GetLayerName(item.GetLayer())}) @ ({pcbnew.ToMM(p.x):.2f}, {pcbnew.ToMM(p.y):.2f})")

# Check silkscreen near J5, J6, J7, JP1-4
print("\n=== 基板上の主要シルクテキスト（J5, J6, J7, J8, J9, JP1-4, J1周辺） ===")
for item in board.GetDrawings():
    if isinstance(item, pcbnew.PCB_TEXT):
        p = item.GetPosition()
        t = item.GetText().replace("\n", "\\n")
        print(f"  [{board.GetLayerName(item.GetLayer())}] '{t}' @ ({pcbnew.ToMM(p.x):.2f}, {pcbnew.ToMM(p.y):.2f})")

# Check J5, J6, J7 pin 1 mark / locking tab direction
for ref in ["J5", "J6", "J7"]:
    fp = board.FindFootprintByReference(ref)
    f_bb = fp.GetBoundingBox(False, False)
    print(f"\n{ref} bbox: x=[{pcbnew.ToMM(f_bb.GetLeft()):.2f}, {pcbnew.ToMM(f_bb.GetRight()):.2f}], y=[{pcbnew.ToMM(f_bb.GetTop()):.2f}, {pcbnew.ToMM(f_bb.GetBottom()):.2f}]")
    # Check F.Fab / F.SilkS lines to see opening / tab orientation
    xs, ys = [], []
    for g in fp.GraphicalItems():
        if board.GetLayerName(g.GetLayer()) == "F.Fab":
            gb = g.GetBoundingBox()
            xs.extend([pcbnew.ToMM(gb.GetLeft()), pcbnew.ToMM(gb.GetRight())])
            ys.extend([pcbnew.ToMM(gb.GetTop()), pcbnew.ToMM(gb.GetBottom())])
    if xs:
        print(f"  F.Fab body: x=[{min(xs):.2f}, {max(xs):.2f}], y=[{min(ys):.2f}, {max(ys):.2f}]")

# Check clearance between J8/J9 shield pads and surrounding copper/zones
print("\n=== J8/J9 シールドパッド周囲の状況 ===")
for ref in ["J8", "J9"]:
    fp = board.FindFootprintByReference(ref)
    for pad in fp.Pads():
        if pad.GetName() == "" and pad.GetAttribute() == pcbnew.PAD_ATTRIB_PTH:
            p = pad.GetPosition()
            print(f"  {ref} Shield PTH @ ({pcbnew.ToMM(p.x):.2f}, {pcbnew.ToMM(p.y):.2f}) net='{pad.GetNetname()}' drill={pcbnew.ToMM(pad.GetDrillSize().x):.2f}")
