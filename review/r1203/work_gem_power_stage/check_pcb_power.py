"""Check PCB placement, trace widths, lengths, and vias for power stage components using pcbnew."""
import math, pcbnew

b = pcbnew.LoadBoard(r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\kicad\pancake.kicad_pcb")
mm = lambda v: v / 1e6

refs = ["U2", "Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7", "R7", "R8", "R40", "D10", "D7", "D8", "D9",
        "R44", "R45", "R46", "R47", "R48", "R49", "C15", "C16", "C17", "C10",
        "R31", "R32", "R33", "R34", "R35", "R36", "C51", "C52", "C53", "C54", "C55", "C56", "NT7"]

print("=== Component positions and layers ===")
for r in refs:
    fp = b.FindFootprintByReference(r)
    if fp:
        p = fp.GetPosition()
        print(f"{r:4s}: ({mm(p.x):6.2f}, {mm(p.y):6.2f}) rot={fp.GetOrientationDegrees():6.1f} layer={fp.GetLayerName()}")

print("\n=== Gate / VCP / CPH / CPL / VDRAIN / Q7 gate trace lengths & widths ===")
target_nets = [
    "Net-(U2-GHA)", "Net-(Q1-G)", "Net-(D7-K)", "Net-(Q2-G)",
    "Net-(U2-GHB)", "Net-(Q3-G)", "Net-(D8-K)", "Net-(Q4-G)",
    "Net-(U2-GHC)", "Net-(Q5-G)", "Net-(D9-K)", "Net-(Q6-G)",
    "Net-(U2-VCP)", "Net-(U2-CPH)", "Net-(U2-CPL)", "Net-(U2-VDRAIN)",
    "Net-(D10-K)", "Net-(U2-IDRIVE)", "Net-(U2-VDS)"
]
net_stats = {n: {"len": 0.0, "widths": set(), "vias": 0, "layers": set()} for n in target_nets}
for tr in b.GetTracks():
    n = tr.GetNetname()
    if n in net_stats:
        if tr.GetClass() == "PCB_VIA":
            net_stats[n]["vias"] += 1
        else:
            p1, p2 = tr.GetStart(), tr.GetEnd()
            l = math.hypot(mm(p2.x - p1.x), mm(p2.y - p1.y))
            net_stats[n]["len"] += l
            net_stats[n]["widths"].add(round(mm(tr.GetWidth()), 3))
            net_stats[n]["layers"].add(tr.GetLayerName())

for n in target_nets:
    st = net_stats[n]
    print(f"{n:18s}: len={st['len']:5.1f}mm  w={sorted(st['widths'])}  vias={st['vias']}  layers={sorted(st['layers'])}")
