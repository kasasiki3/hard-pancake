import pcbnew
import math

board = pcbnew.LoadBoard("kicad/pancake.kicad_pcb")
def mm(v): return v / 1e6

# Check R18 (BOOT0) distance to U3.45 (PB8)
u3 = board.FindFootprintByReference("U3")
u3_pads = {p.GetNumber(): (mm(p.GetPosition().x), mm(p.GetPosition().y), p.GetNetname()) for p in u3.Pads()}
r18 = board.FindFootprintByReference("R18")
for p in r18.Pads():
    if p.GetNetname() == "Net-(U3-PB8)":
        d = math.hypot(u3_pads["45"][0]-mm(p.GetPosition().x), u3_pads["45"][1]-mm(p.GetPosition().y))
        print(f"R18 (BOOT0 10k) pad2 @ ({mm(p.GetPosition().x):.2f},{mm(p.GetPosition().y):.2f}), dist to U3.45(PB8) = {d:.2f} mm")

# Check +3V3 decoupling caps GND via distances
caps = ["C28", "C29", "C30", "C31", "C32", "C33", "C34", "C37", "C48", "C49"]
gnd_vias = []
v33_vias = []
for t in board.GetTracks():
    if isinstance(t, pcbnew.PCB_VIA):
        if t.GetNetname() == "GND":
            gnd_vias.append((mm(t.GetPosition().x), mm(t.GetPosition().y)))
        elif t.GetNetname() == "+3V3":
            v33_vias.append((mm(t.GetPosition().x), mm(t.GetPosition().y)))

print("\n=== Decoupling Cap Pad-to-Via Distances ===")
for cref in caps:
    fp = board.FindFootprintByReference(cref)
    if not fp: continue
    for p in fp.Pads():
        px, py = mm(p.GetPosition().x), mm(p.GetPosition().y)
        net = p.GetNetname()
        if net == "GND":
            dmin = min(math.hypot(px-vx, py-vy) for vx, vy in gnd_vias)
            print(f"  {cref} ({fp.GetValue()}) GND pad @ ({px:.2f},{py:.2f}): nearest GND via = {dmin:.2f} mm")
        elif net == "+3V3":
            dmin = min(math.hypot(px-vx, py-vy) for vx, vy in v33_vias)
            print(f"  {cref} ({fp.GetValue()}) +3V3 pad @ ({px:.2f},{py:.2f}): nearest +3V3 via = {dmin:.2f} mm")
