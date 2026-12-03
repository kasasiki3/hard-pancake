# -*- coding: utf-8 -*-
import os, math
import pcbnew

ROOT = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ"
b = pcbnew.LoadBoard(os.path.join(ROOT, "kicad", "pancake.kicad_pcb"))
MM = 1e-6

print("=== TRACKS / PADS IN VBUS NECK REGION (x=22..32, y=43..55) ===")
for fp in b.GetFootprints():
    for pad in fp.Pads():
        p = pad.GetPosition()
        x, y = p.x*MM, p.y*MM
        if 22 <= x <= 32 and 43 <= y <= 55:
            ls = [b.GetLayerName(l) for l in [pcbnew.F_Cu, pcbnew.In1_Cu, pcbnew.In2_Cu, pcbnew.B_Cu] if pad.GetLayerSet().Contains(l)]
            print(f"  PAD {fp.GetReference()}.{pad.GetNumber()} ({pad.GetNetname()}) @ ({x:.2f},{y:.2f}) sz={pad.GetSize().x*MM:.2f}x{pad.GetSize().y*MM:.2f} layers={ls}")

print("\n=== TRACKS ON B.Cu & In2.Cu IN x=22..32, y=43..55 ===")
for t in b.GetTracks():
    if isinstance(t, pcbnew.PCB_VIA): continue
    l = b.GetLayerName(t.GetLayer())
    if l not in ("B.Cu", "In2.Cu", "F.Cu"): continue
    s, e = t.GetStart(), t.GetEnd()
    x0, y0, x1, y1 = s.x*MM, s.y*MM, e.x*MM, e.y*MM
    if max(x0, x1) >= 22 and min(x0, x1) <= 32 and max(y0, y1) >= 43 and min(y0, y1) <= 55:
        print(f"  TRK {l:<6s} w={t.GetWidth()*MM:.2f} ({t.GetNetname()}) ({x0:.1f},{y0:.1f})->({x1:.1f},{y1:.1f})")

print("\n=== IPC-2152 / IPC-2221 CALCULATIONS ===")
# IPC-2221: I = k * dT^0.44 * A_mil2^0.725 (k=0.048 ext, 0.024 int)
# IPC-2152 with plane 0.21mm below: roughly 1.35-1.5x current for same dT (or ~0.45-0.55x dT for same current)
for name, A_mm2, ext, currents in [
    ("VBUS neck F.Cu 2.6mm x 35um", 2.6*0.035, True, [15, 18, 20, 30, 40]),
    ("SLx F.Cu 4.4mm x 35um", 4.4*0.035, True, [15, 20, 30, 40]),
    ("Via D=0.3mm tp=25um (A=0.0255mm2)", math.pi*0.325*0.025, True, [1.5, 2.0, 3.0, 4.0, 5.1, 6.9]),
    ("Via D=0.3mm tp=20um (A=0.0201mm2)", math.pi*0.320*0.020, True, [1.5, 2.0, 3.0, 4.0, 5.1, 6.9]),
]:
    A_mil2 = A_mm2 / (0.0254**2)
    k = 0.048 if ext else 0.024
    print(f"  {name} (A={A_mm2:.4f}mm2 = {A_mil2:.1f}mil2):")
    for I in currents:
        dT_2221 = (I / (k * (A_mil2**0.725))) ** (1.0/0.44)
        J = I / A_mm2
        print(f"    I={I:4.1f}A: J={J:6.1f} A/mm2 | IPC-2221 dT={dT_2221:6.1f} C")
