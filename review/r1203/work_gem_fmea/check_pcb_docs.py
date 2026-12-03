import pcbnew
from pathlib import Path

pcb_path = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\kicad\pancake.kicad_pcb"
board = pcbnew.LoadBoard(pcb_path)

def mm(v):
    return pcbnew.ToMM(v)

# Board bbox
bbox = board.GetBoardEdgesBoundingBox()
print(f"Board size: {mm(bbox.GetWidth()):.2f} x {mm(bbox.GetHeight()):.2f} mm, origin=({mm(bbox.GetX()):.2f}, {mm(bbox.GetY()):.2f})")

# Mounting holes
print("\n--- Mounting holes / H* ---")
for fp in sorted(board.GetFootprints(), key=lambda f: f.GetReference()):
    ref = fp.GetReference()
    if ref.startswith("H") or "Mounting" in fp.GetFPIDAsString():
        pos = fp.GetPosition()
        pads = [(p.GetName(), mm(p.GetDrillSize().x), p.GetAttribute()) for p in fp.Pads()]
        print(f"  {ref}: ({mm(pos.x):.2f}, {mm(pos.y):.2f}) {fp.GetFPIDAsString()} pads={pads}")

# Test points
print("\n--- Test points ---")
for fp in sorted(board.GetFootprints(), key=lambda f: f.GetReference()):
    ref = fp.GetReference()
    if ref.startswith("TP"):
        pos = fp.GetPosition()
        layer = board.GetLayerName(fp.GetLayer())
        val = fp.GetValue()
        nets = [p.GetNetname() for p in fp.Pads()]
        print(f"  {ref:4s} ({val:8s}): ({mm(pos.x):5.2f}, {mm(pos.y):5.2f}) layer={layer} net={nets}")

# Key connectors & jumpers & diodes & ICs
print("\n--- Key parts (pos, rot, layer, pads) ---")
key_refs = ["J1","J2","J3","J4","J5","J6","J7","J8","J9","JP1","JP2","JP3","JP4",
            "Q1","Q2","Q3","Q4","Q5","Q6","Q7","D1","D2","D3","D6","D7","D8","D9","D10",
            "C1","C2","C3","C41","U1","U2","U3","U4","U5","U6","U7","U8","U9","U10",
            "TH1","TH2","TH3","R44","R45","R46","R47","R48","R49","NT7"]
for ref in key_refs:
    fp = board.FindFootprintByReference(ref)
    if not fp:
        print(f"  {ref}: NOT FOUND")
        continue
    pos = fp.GetPosition()
    rot = fp.GetOrientationDegrees()
    layer = board.GetLayerName(fp.GetLayer())
    pinfo = []
    for p in fp.Pads():
        pp = p.GetPosition()
        pinfo.append(f"{p.GetName()}:({mm(pp.x):.1f},{mm(pp.y):.1f})[{p.GetNetname()}]")
    if len(pinfo) > 8:
        pinfo = pinfo[:4] + ["..."] + pinfo[-2:]
    print(f"  {ref:4s} ({fp.GetValue()[:16]:16s}): ({mm(pos.x):5.2f}, {mm(pos.y):5.2f}) rot={rot:6.1f} {layer} | {' '.join(pinfo)}")

# Silkscreen text on F.SilkS and B.SilkS
print("\n--- Board Graphic Texts ---")
for d in board.GetDrawings():
    if isinstance(d, pcbnew.PCB_TEXT):
        pos = d.GetPosition()
        layer = board.GetLayerName(d.GetLayer())
        print(f"  [{layer}] ({mm(pos.x):5.2f}, {mm(pos.y):5.2f}) h={mm(d.GetTextHeight()):.2f} w={mm(d.GetTextThickness()):.2f}: {d.GetText()!r}")

# Check B.Cu footprints
b_fps = [fp.GetReference() for fp in board.GetFootprints() if board.GetLayerName(fp.GetLayer()) != "F.Cu"]
print(f"\nNon-F.Cu footprints: {b_fps}")

# Check zones count
print(f"Zones count: {board.Zones().size()}")
