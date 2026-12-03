# -*- coding: utf-8 -*-
import os, json, math
import numpy as np
import pcbnew

ROOT = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ"
PCB_PATH = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
b = pcbnew.LoadBoard(PCB_PATH)
MM = 1e-6

print("=== 1. COMPARE r1130 grid02.npz (thermal_fast.py) vs CURRENT grid_now02.npz ===")
old_path = os.path.join(ROOT, "review", "r1130", "work_opus", "grid02.npz")
new_path = os.path.join(ROOT, "review", "r1203", "work_layout_power", "grid_now02.npz")
if os.path.exists(old_path):
    d_old = np.load(old_path); m_old = json.loads(str(d_old["meta"]))
    d_new = np.load(new_path); m_new = json.loads(str(d_new["meta"]))
    N_old, N_new = d_old["net"], d_new["net"]
    C_old = {v: int(k) for k, v in m_old["names"].items()}
    C_new = {v: int(k) for k, v in m_new["names"].items()}
    S_old, S_new = m_old["S"], m_new["S"]
    print(f"  old shape={N_old.shape} S={S_old} | new shape={N_new.shape} S={S_new}")
    for net in ["VBUS", "GND", "Net-(J1-Pin_2)", "Net-(J2-Pin_1)", "Net-(J3-Pin_1)", "Net-(J4-Pin_1)"]:
        co, cn = C_old.get(net, -1), C_new.get(net, -1)
        ao = [(N_old[l] == co).sum() * S_old**2 for l in range(4)]
        an = [(N_new[l] == cn).sum() * S_new**2 for l in range(4)]
        print(f"  {net:<16s} area(mm2) old={[round(x,1) for x in ao]} -> new={[round(x,1) for x in an]}")
    # Check VBUS width at x=25..29 in old vs new
    print("  VBUS widths at x=24..30 (y=40..62):")
    for x in [24, 25, 26, 27, 28, 29, 30, 38, 44]:
        io = int(round((x - m_old["X0"]) / S_old - 0.5))
        inew = int(round((x - m_new["X0"]) / S_new - 0.5))
        j0o, j1o = int((40 - m_old["Y0"]) / S_old), int((62 - m_old["Y0"]) / S_old)
        j0n, j1n = int((40 - m_new["Y0"]) / S_new), int((62 - m_new["Y0"]) / S_new)
        wo = [round((N_old[l, j0o:j1o, io] == C_old["VBUS"]).sum() * S_old, 1) for l in range(4)]
        wn = [round((N_new[l, j0n:j1n, inew] == C_new["VBUS"]).sum() * S_new, 1) for l in range(4)]
        print(f"    x={x:2d}: old(F,I1,I2,B)={wo} -> new={wn}")
else:
    print("  old grid02.npz not found at", old_path)

print("\n=== 2. HEATSINK AREA CHECK: thermal_fast.py (x=8..68, y=51..71) vs readme (y=50..62) ===")
# Check what components/leads are on B.Cu in y=50..71
for ref in ["J1", "J2", "J3", "J4", "Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7", "R11", "R13", "R15"]:
    fp = b.FindFootprintByReference(ref)
    bb = fp.GetBoundingBox()
    pos = fp.GetPosition()
    print(f"  {ref:3s}: center=({pos.x*MM:5.1f},{pos.y*MM:5.1f}) bbox=({bb.GetLeft()*MM:5.1f},{bb.GetTop()*MM:5.1f})-({bb.GetRight()*MM:5.1f},{bb.GetBottom()*MM:5.1f})")

# Count B.Cu copper area in (8..68, 51..71) vs (14..65, 50..62)
d_new = np.load(new_path); m_new = json.loads(str(d_new["meta"]))
N_new = d_new["net"]; S_new = m_new["S"]; X0, Y0 = m_new["X0"], m_new["Y0"]
for label, (x0, y0, x1, y1) in [
    ("thermal_fast.py (8..68, 51..71)", (8, 51, 68, 71)),
    ("readme keepout (14..65, 50..62)", (14, 50, 65, 62)),
    ("y=50..62 full width (8..68, 50..62)", (8, 50, 68, 62)),
]:
    i0, i1 = int((x0 - X0) / S_new), int((x1 - X0) / S_new) + 1
    j0, j1 = int((y0 - Y0) / S_new), int((y1 - Y0) / S_new) + 1
    cu_area = (N_new[3, j0:j1, i0:i1] > 0).sum() * S_new**2
    tot_area = (x1 - x0) * (y1 - y0)
    print(f"  {label}: box={tot_area:.0f}mm2, B.Cu copper={cu_area:.1f}mm2 (G_sheet@3W/mK,0.5mm = {3.0/0.5e-3 * cu_area*1e-6:.2f} W/K)")

print("\n=== 3. FET Q1..Q7 DRAIN THERMAL VIAS & UNDERNEATH COPPER ===")
vias = []
for t in b.GetTracks():
    if isinstance(t, pcbnew.PCB_VIA):
        p = t.GetPosition()
        vias.append((p.x*MM, p.y*MM, t.GetDrillValue()*MM, t.GetWidth(pcbnew.F_Cu)*MM, t.GetNetname()))

for q in ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7"]:
    fp = b.FindFootprintByReference(q)
    pad5 = [p for p in fp.Pads() if p.GetNumber() == "5"][0]
    pbb = pad5.GetBoundingBox()
    px0, py0, px1, py1 = pbb.GetLeft()*MM, pbb.GetTop()*MM, pbb.GetRight()*MM, pbb.GetBottom()*MM
    net = pad5.GetNetname()
    # Vias of same net within 2.0mm of pad5 bbox
    near = []
    in_pad = []
    for vx, vy, dr, dia, vnet in vias:
        if vnet != net: continue
        dx = max(px0 - vx, 0.0, vx - px1)
        dy = max(py0 - vy, 0.0, vy - py1)
        dist = math.hypot(dx, dy)
        if dist <= 2.0:
            near.append((dist, vx, vy, dr))
        if dist < dr/2 + 0.05:
            in_pad.append((dist, vx, vy, dr))
    # Check what net is directly under pad5 center on In1, In2, B.Cu
    cx, cy = (px0+px1)/2, (py0+py1)/2
    ii, jj = int(round((cx - X0)/S_new - 0.5)), int(round((cy - Y0)/S_new - 0.5))
    under = [m_new["names"].get(str(int(N_new[l, jj, ii])), "NONE") for l in range(4)]
    print(f"  {q} ({net:<14s}) pad5=({px0:.1f},{py0:.1f})-({px1:.1f},{py1:.1f}) | vias<=2mm: {len(near)} (min_d={min([v[0] for v in near], default=99):.2f}mm, in_pad={len(in_pad)}) | stack(F,I1,I2,B)={under}")

print("\n=== 4. XT60 & MOTOR PAD BARREL CURRENT CAPACITY ===")
# Plating thickness 25um (standard JLC) and 20um (IPC Class 2 min)
for name, holes in [
    ("J1 XT60+ / XT60- (1x D=2.7mm PTH)", [(2.7, 1)]),
    ("J2/J3/J4 MotorPad (1x D=2.8 + 4x D=1.3 + 20x D=0.3)", [(2.8, 1), (1.3, 4), (0.3, 20)]),
    ("Single 0.3mm via", [(0.3, 1)]),
]:
    for tp_um in (20, 25):
        area_mm2 = sum(cnt * math.pi * (d + tp_um*1e-3) * (tp_um*1e-3) for d, cnt in holes)
        # Equivalent 1oz trace width (35um)
        eq_w = area_mm2 / 0.035
        # Barrel resistance across 1.6mm board at 20C
        R_mOhm = 1.724e-8 * 1.6e-3 / (area_mm2 * 1e-6) * 1e3
        print(f"  {name} (tp={tp_um}um): A_barrel={area_mm2:.3f}mm2 (eq 1oz W={eq_w:.1f}mm), R_1.6mm={R_mOhm:.3f}mOhm, J@30A={30/area_mm2:.1f}A/mm2, J@40A={40/area_mm2:.1f}A/mm2")
