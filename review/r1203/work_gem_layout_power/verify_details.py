# -*- coding: utf-8 -*-
import os, json, math
import numpy as np
import pcbnew

ROOT = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ"
PCB_PATH = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
b = pcbnew.LoadBoard(PCB_PATH)
MM = 1e-6

print("=== 1. Q7 PAD 5 ACTUAL POLYGON vs BATT- VIAS ===")
fp_q7 = b.FindFootprintByReference("Q7")
pad5 = [p for p in fp_q7.Pads() if p.GetNumber() == "5"][0]
poly = pad5.GetEffectivePolygon(pcbnew.F_Cu)
# Get all vias on Net-(J1-Pin_2)
vias_bm = []
for t in b.GetTracks():
    if isinstance(t, pcbnew.PCB_VIA) and t.GetNetname() == "Net-(J1-Pin_2)":
        p = t.GetPosition()
        dr = t.GetDrillValue()*MM
        dia = t.GetWidth(pcbnew.F_Cu)*MM
        # Exact distance from point to polygon
        dist_nm = poly.Distance(p)
        dist_mm = dist_nm * MM
        vias_bm.append((dist_mm, p.x*MM, p.y*MM, dr, dia))
vias_bm.sort()
print(f"  Total BATT- vias: {len(vias_bm)}")
for dist_mm, x, y, dr, dia in vias_bm[:10]:
    print(f"    via ({x:5.2f}, {y:5.2f}) dr={dr:.2f} dia={dia:.2f} | center-to-pad5-edge = {dist_mm:.3f} mm (hole-edge={dist_mm-dr/2:.3f}mm, cu-edge={dist_mm-dia/2:.3f}mm)")

print("\n=== 2. VBUS NECK DETAIL (x=22..31, y=42..55) ===")
d = np.load(os.path.join(ROOT, "review", "r1203", "work_layout_power", "grid_now01.npz"))
m = json.loads(str(d["meta"]))
NET = d["net"]; S = m["S"]; X0, Y0 = m["X0"], m["Y0"]
CODE = {v: int(k) for k, v in m["names"].items()}
cv = CODE["VBUS"]
for x in [22.0, 23.0, 24.0, 25.0, 26.0, 27.0, 28.0, 29.0, 30.0]:
    i = int(round((x - X0) / S - 0.5))
    segs_f = []
    segs_i2 = []
    for l, out in [(0, segs_f), (2, segs_i2)]:
        col = (NET[l, :, i] == cv)
        s = None
        for j in range(int((40-Y0)/S), int((60-Y0)/S)):
            if col[j] and s is None: s = j
            if not col[j] and s is not None:
                out.append((round(Y0 + s*S, 1), round(Y0 + j*S, 1)))
                s = None
    print(f"  x={x:4.1f}: F.Cu y={segs_f} | In2.Cu y={segs_i2}")

print("\n=== 3. GND VIAS AROUND R11, R13, R15, Q7.S, C1..C3, C19..C26 ===")
gnd_vias = []
for t in b.GetTracks():
    if isinstance(t, pcbnew.PCB_VIA) and t.GetNetname() == "GND":
        p = t.GetPosition()
        gnd_vias.append((p.x*MM, p.y*MM, t.GetDrillValue()*MM))

def count_vias_in(vlist, x0, y0, x1, y1):
    hits = [(x, y, dr) for x, y, dr in vlist if x0 <= x <= x1 and y0 <= y <= y1]
    return hits

for label, box in [
    ("R15.2 island (63.9..68.3, 48.8..55.0)", (63.8, 48.5, 68.5, 55.2)),
    ("R11.2+R13.2 island (27.1..33.9, 48.8..56.0)", (27.0, 48.5, 34.0, 56.2)),
    ("Q7.S island (8.5..14.0, 68.0..72.6)", (8.5, 68.0, 14.0, 72.6)),
    ("C1.2 GND (29.0..34.0, 35.5..39.5)", (29.0, 35.5, 34.0, 39.5)),
    ("C2.2 GND (46.5..51.5, 35.5..39.5)", (46.5, 35.5, 51.5, 39.5)),
    ("C3.2 GND (64.0..69.0, 35.5..39.5)", (64.0, 35.5, 69.0, 39.5)),
]:
    hits = count_vias_in(gnd_vias, *box)
    print(f"  {label}: {len(hits)} vias -> {[(round(x,1), round(y,1)) for x,y,_ in hits]}")

print("\n=== 4. GND CROSS-SECTION SCAN (x=12..66, y=35..73) ===")
cg = CODE["GND"]
T_CU = [35e-6, 17.5e-6, 17.5e-6, 35e-6]
min_gnd = (1e9, 0, [])
for x in np.arange(12.0, 66.0, 1.0):
    i = int(round((x - X0) / S - 0.5))
    j0, j1 = int((35.0 - Y0) / S), int((72.5 - Y0) / S)
    ws = [(NET[l, j0:j1, i] == cg).sum() * S for l in range(4)]
    a = sum(w * t * 1e3 for w, t in zip(ws, T_CU))
    if a < min_gnd[0]: min_gnd = (a, x, [round(w,1) for w in ws])
print(f"  GND min area (y=35..72.5): x={min_gnd[1]:.1f}mm, A={min_gnd[0]:.3f}mm2, W(F,I1,I2,B)={min_gnd[2]}")

print("\n=== 5. HF LOOP & DECOUPLING PLACEMENT ===")
for ph, caps, qh, ql, rsh, c_el, c_mid in [
    ("A", ("C45", "C60"), "Q1", "Q2", "R11", "C1", ("C19", "C20")),
    ("B", ("C46", "C61"), "Q3", "Q4", "R13", "C2", ("C22", "C23")),
    ("C", ("C47", "C62"), "Q5", "Q6", "R15", "C3", ("C25", "C26")),
]:
    fp_qh = b.FindFootprintByReference(qh)
    fp_ql = b.FindFootprintByReference(ql)
    p_hd = [p for p in fp_qh.Pads() if p.GetNumber()=="5"][0].GetPosition()
    p_ls = [p for p in fp_ql.Pads() if p.GetNumber()=="2"][0].GetPosition()
    print(f"  Phase {ph}: {qh}.D=({p_hd.x*MM:.1f},{p_hd.y*MM:.1f}), {ql}.S=({p_ls.x*MM:.1f},{p_ls.y*MM:.1f})")
    for c in caps + c_mid + (c_el,):
        fpc = b.FindFootprintByReference(c)
        p1 = [p for p in fpc.Pads() if p.GetNumber()=="1"][0].GetPosition()
        p2 = [p for p in fpc.Pads() if p.GetNumber()=="2"][0].GetPosition()
        d_hd = math.hypot((p1.x-p_hd.x)*MM, (p1.y-p_hd.y)*MM)
        d_ls = math.hypot((p2.x-p_ls.x)*MM, (p2.y-p_ls.y)*MM)
        # Count GND vias within 2.5mm of pad 2 if pad 2 is GND
        p2_net = [p for p in fpc.Pads() if p.GetNumber()=="2"][0].GetNetname()
        nv_gnd = sum(1 for vx, vy, _ in gnd_vias if math.hypot(vx - p2.x*MM, vy - p2.y*MM) <= 2.5) if p2_net == "GND" else -1
        print(f"    {c:3s} ({fpc.GetValue():<10s}): P1=({p1.x*MM:5.1f},{p1.y*MM:5.1f}) d->{qh}.D={d_hd:4.1f}mm | P2({p2_net:<12s})=({p2.x*MM:5.1f},{p2.y*MM:5.1f}) d->{ql}.S={d_ls:4.1f}mm gnd_vias<=2.5mm:{nv_gnd}")

print("\n=== 6. HAND SOLDERING THERMAL CONDUCTANCE ESTIMATE (J1 XT60, J2-J4 MotorPad) ===")
# Thermal conductivity of copper = 398 W/mK. Sheet thermal conductance G_sq = k * t
# Outer 35um: 398 * 35e-6 = 0.01393 W/K per square
# Inner 17.5um: 398 * 17.5e-6 = 0.006965 W/K per square
# Radial conduction from radius r0 to R_eff (say 15mm): G_rad = 2*pi*k*t / ln(R_eff/r0)
k_cu = 398.0
for name, r0_mm, R_mm, layers_t_um in [
    ("J1.1 (XT60+, SOLID F+In2+B)", 2.05, 15.0, [35, 17.5, 35]),
    ("J1.2 (XT60-, SOLID F+In1+In2+B)", 2.05, 10.0, [35, 17.5, 17.5, 35]),
    ("J2/J3/J4 (MotorPad 6x6, SOLID F+B connected + In1/In2 island 43mm2)", 3.0, 10.0, [35, 35]),
]:
    G_rad = sum(2 * math.pi * k_cu * (t * 1e-6) / math.log(R_mm / r0_mm) for t in layers_t_um)
    # Power needed to maintain dT = 250K (25C -> 275C solder melt+margin)
    P_250K = G_rad * 250.0
    print(f"  {name}: G_rad={G_rad:.3f} W/K -> steady P for dT=250K: {P_250K:.1f} W")
