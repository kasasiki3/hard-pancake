"""1) Q7.5を含む全SMDパッドとビアの銅・マスク・ペースト干渉の厳密検査
2) CPL/BOMの全極性部品のピン1方向・オフセット検算
3) RLM25シャント抵抗の2次元電極シート抵抗＋基板パッド連成有限差分解析
"""
import csv
import json
import math
import os
import sys

import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
PCB_PATH = os.path.join(ROOT, "kicad", "pancake.kicad_pcb")
CPL_PATH = os.path.join(ROOT, "review", "r1130", "jlc", "pancake_cpl_jlc.csv")
BOM_PATH = os.path.join(ROOT, "review", "r1130", "jlc", "pancake_bom_jlc.csv")
OUT_DIR = os.path.dirname(os.path.abspath(__file__))

def step1_kicad():
    import pcbnew
    import shapely
    from shapely.geometry import Point, Polygon

    b = pcbnew.LoadBoard(PCB_PATH)

    print("=== 1. Q7.5 パッド形状 & 近接ビア厳密検査 (F.Cu / F.Mask / F.Paste) ===")
    q7 = b.FindFootprintByReference("Q7")
    p5 = [p for p in q7.Pads() if p.GetNumber() == "5"][0]
    polys = {}
    for lname, lid in [("F.Cu", pcbnew.F_Cu), ("F.Mask", pcbnew.F_Mask), ("F.Paste", pcbnew.F_Paste)]:
        ps = pcbnew.SHAPE_POLY_SET()
        p5.TransformShapeToPolygon(ps, lid, 0, 1000, pcbnew.ERROR_OUTSIDE)
        lst = []
        for k in range(ps.OutlineCount()):
            o = ps.Outline(k)
            lst.append(Polygon([(o.CPoint(i).x/1e6, o.CPoint(i).y/1e6) for i in range(o.PointCount())]).buffer(0))
        polys[lname] = shapely.unary_union(lst)
        print(f"  Q7.5 {lname:7s} bounds: {[round(x,3) for x in polys[lname].bounds]}, area={polys[lname].area:.2f} mm^2")

    # Q7周辺のビアを全列挙
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            vx, vy = t.GetPosition().x/1e6, t.GetPosition().y/1e6
            if 6.0 <= vx <= 16.0 and 61.0 <= vy <= 72.5:
                vd = t.GetDrillValue()/1e6
                vw = t.GetWidth(pcbnew.F_Cu)/1e6
                pt = Point(vx, vy)
                drill_p = pt.buffer(vd/2)
                ring_p = pt.buffer(vw/2)
                d_cu_drill = polys["F.Cu"].distance(drill_p)
                d_cu_ring = polys["F.Cu"].distance(ring_p)
                d_mask_drill = polys["F.Mask"].distance(drill_p)
                d_paste_drill = polys["F.Paste"].distance(drill_p)
                ov_ring = polys["F.Cu"].intersection(ring_p).area
                ov_mask = polys["F.Mask"].intersection(ring_p).area
                ls = t.GetLayerSet()
                f_mask_open = ls.Contains(pcbnew.F_Mask)
                b_mask_open = ls.Contains(pcbnew.B_Mask)
                if d_cu_ring < 0.5:
                    print(f"  Via ({vx:6.2f},{vy:6.2f}) net={t.GetNetname():15s} w={vw} dr={vd} F_Mask={f_mask_open}: "
                          f"Cu..drill={d_cu_drill:.3f}mm, Cu..ring={d_cu_ring:.3f}mm(ov={ov_ring:.3f}mm2), "
                          f"Mask..drill={d_mask_drill:.3f}mm(ov_ring={ov_mask:.3f}mm2), Paste..drill={d_paste_drill:.3f}mm")

    print("\n=== 2. 全SMDパッドのF.Mask開口とビアドリル距離 < 0.15mm 全件スキャン ===")
    vias = []
    for t in b.GetTracks():
        if t.Type() == pcbnew.PCB_VIA_T:
            vias.append((t.GetPosition().x/1e6, t.GetPosition().y/1e6, t.GetWidth(pcbnew.F_Cu)/1e6,
                         t.GetDrillValue()/1e6, t.GetNetname()))
    hits = []
    for f in b.Footprints():
        ref = f.GetReference()
        if ref.startswith("NT"):
            continue
        for p in f.Pads():
            if p.GetAttribute() == pcbnew.PAD_ATTRIB_SMD and p.IsOnLayer(pcbnew.F_Mask):
                ps = pcbnew.SHAPE_POLY_SET()
                p.TransformShapeToPolygon(ps, pcbnew.F_Mask, 0, 2000, pcbnew.ERROR_OUTSIDE)
                mp = shapely.unary_union([Polygon([(ps.Outline(k).CPoint(i).x/1e6, ps.Outline(k).CPoint(i).y/1e6)
                                                   for i in range(ps.Outline(k).PointCount())]).buffer(0)
                                          for k in range(ps.OutlineCount())])
                for vx, vy, vw, vd, vn in vias:
                    dp = Point(vx, vy).buffer(vd/2)
                    dist = mp.distance(dp)
                    if dist < 0.15:
                        hits.append((dist, ref, p.GetNumber(), p.GetNetname(), vx, vy, vw, vd, vn))
    print(f"  Found {len(hits)} vias with F.Mask_pad..via_drill < 0.15mm:")
    for h in sorted(hits):
        print(f"    mask..drill={h[0]:.3f}mm | {h[1]}.{h[2]}({h[3]}) <-> via({h[4]:.2f},{h[5]:.2f}) w={h[6]} dr={h[7]} net={h[8]}")

    print("\n=== 3. CPL / BOM と KiCad パッド1座標の照合 ===")
    cpl = {}
    with open(CPL_PATH, encoding="utf-8-sig") as fp:
        for r in csv.DictReader(fp):
            cpl[r["Designator"]] = (float(r["Mid X"].replace("mm","")), float(r["Mid Y"].replace("mm","")),
                                    float(r["Rotation"]), r["Layer"])
    bom_lcsc = {}
    with open(BOM_PATH, encoding="utf-8-sig") as fp:
        for r in csv.DictReader(fp):
            for d in r["Designator"].split(","):
                bom_lcsc[d.strip()] = (r["LCSC Part #"], r["Comment"], r["Footprint"])

    print(f"  CPL count={len(cpl)}, BOM total refs={len(bom_lcsc)}")
    polar_refs = [r for r in sorted(cpl) if r[0] in ("D","Q","U","Y") or r in ("C1","C2","C3")]
    for ref in polar_refs:
        f = b.FindFootprintByReference(ref)
        fx, fy = f.GetPosition().x/1e6, f.GetPosition().y/1e6
        frot = f.GetOrientationDegrees()
        p1 = [p for p in f.Pads() if p.GetNumber() == "1"][0]
        p1x, p1y = p1.GetPosition().x/1e6, p1.GetPosition().y/1e6
        cx, cy, crot, clay = cpl[ref]
        lcsc, comm, fpname = bom_lcsc.get(ref, ("?","?","?"))
        # Pin1 relative to footprint center in KiCad (y down)
        dx, dy = p1x - fx, p1y - fy
        print(f"  {ref:4s} ({comm:15s} {lcsc:9s}): KiCad=({fx:6.2f},{fy:6.2f}) rot={frot:6.1f} P1_rel=({dx:+5.2f},{dy:+5.2f}) | CPL=({cx:6.2f},{cy:7.2f}) rot={crot:5.1f}")

    # GLクランプ D7-D9 とDRVピンの実距離・ビア距離
    print("\n=== 4. D7-D9 (GLx clamp), C12-C17 (DRV passives), R40/D10 の実配線・距離 ===")
    u2 = b.FindFootprintByReference("U2")
    u2_pads = {p.GetNumber(): (p.GetPosition().x/1e6, p.GetPosition().y/1e6) for p in u2.Pads()}
    for dref, glpin in [("D7","10"), ("D8","15"), ("D9","20")]:
        df = b.FindFootprintByReference(dref)
        p1 = [p for p in df.Pads() if p.GetNumber() == "1"][0]
        p2 = [p for p in df.Pads() if p.GetNumber() == "2"][0]
        p1xy = (p1.GetPosition().x/1e6, p1.GetPosition().y/1e6)
        p2xy = (p2.GetPosition().x/1e6, p2.GetPosition().y/1e6)
        upxy = u2_pads[glpin]
        # nearest GND via to p2
        gvs = sorted((math.hypot(vx-p2xy[0], vy-p2xy[1]), vx, vy) for vx,vy,_,_,vn in vias if vn == "GND")
        print(f"  {dref}: U2.{glpin}{upxy} -> K{p1xy} (dist={math.hypot(upxy[0]-p1xy[0],upxy[1]-p1xy[1]):.2f}mm), "
              f"A{p2xy} -> nearest GND via ({gvs[0][1]:.2f},{gvs[0][2]:.2f}) dist={gvs[0][0]:.2f}mm")

if "kicad" in sys.argv:
    step1_kicad()
    sys.exit(0)

# Step 2: Shunt 2D two-layer finite-difference solver (scipy)
import scipy.sparse as sp
import scipy.sparse.linalg as spl

print("\n=== 5. シャント抵抗 RLM25 2層有限差分ケルビン誤差解析 ===")
# RLM25: L=6.4mm (x=-3.2..+3.2), W=3.2mm (y=-1.6..+1.6)
# Pad1 (SP側): width(y)=4.0mm (-2.0..+2.0), length(x)=3.1mm (-3.75..-0.65)
# Pad2 (GND側): width(y)=4.0mm (-2.0..+2.0), length(x)=3.1mm (+0.65..+3.75)
# Electrode overlap: x=-3.2..-0.65 (2.55mm) and x=+0.65..+3.2 (2.55mm), y=-1.6..+1.6
# Element (unplated center): x=-0.6..+0.6 (1.2mm), y=-1.6..+1.6 (3.2mm) -> 0.375 squares.
# Low-side FET source enters Pad1 from bottom edge (y = +2.0mm, x = -3.75..-0.80 approx)
# GND vias leave Pad2 from bottom edge (A/B: y = +2.0mm) or right+bottom edge (C: x = +3.75mm & y = +2.0mm)
# Kelvin sense tap: inner edge center (x = -0.65, y = 0.0) and (x = +0.65, y = 0.0)

h = 0.05 # 50 um grid
xs = np.arange(-3.8, 3.8 + 1e-9, h)
ys = np.arange(-2.0, 2.0 + 1e-9, h)
NX, NY = len(xs), len(ys)
XX, YY = np.meshgrid(xs, ys) # (NY, NX)

def solve_shunt(rs_elec_mohm, gnd_exit="bottom", temp_c=25.0):
    alpha_cu = 0.00393
    alpha_mn = 0.000075
    f_cu = 1.0 + alpha_cu * (temp_c - 25.0)
    f_mn = 1.0 + alpha_mn * (temp_c - 25.0)

    # Layer 0: PCB 1oz Cu pads (Rs = 0.493 mOhm/sq * f_cu)
    rs_cu = (1.0 / (5.8e7 * 35e-6)) * 1e3 * f_cu # mOhm/sq
    pad1 = (XX >= -3.75) & (XX <= -0.65) & (np.abs(YY) <= 2.0)
    pad2 = (XX >= 0.65) & (XX <= 3.75) & (np.abs(YY) <= 2.0)
    cu_mask = pad1 | pad2

    # Layer 1: Shunt body (x in -3.2..3.2, y in -1.6..1.6)
    sh_mask = (np.abs(XX) <= 3.2) & (np.abs(YY) <= 1.6)
    elem_mask = (np.abs(XX) < 0.6) & sh_mask
    elec_mask = (np.abs(XX) >= 0.6) & sh_mask

    # Calibrate center element Rs so that ideal uniform 1D resistance between x=-0.65 and x=+0.65 at 25C is 0.500 mOhm
    # Wait: total R = R_elem + 2 * R_spreading. At 25C in 4-wire test, RLM25 is trimmed to 0.500 mOhm at standard sense points!
    # Let's first set Rs_elem so that uniform y-current gives V(-0.65,0)-V(+0.65,0) = 0.500 mOhm at 25C.
    rs_sh = np.zeros((NY, NX))
    # Initial: center 1.2mm / 3.2mm = 0.375 sq -> Rs_elem ~ 1.25 mOhm/sq
    rs_elem_base = (0.500 - 2 * (0.05 / 3.2) * rs_elec_mohm) / (1.2 / 3.2)
    rs_sh[elem_mask] = rs_elem_base * f_mn
    rs_sh[elec_mask] = rs_elec_mohm * (f_cu if rs_elec_mohm < 0.1 else f_mn)

    # Solder vertical conductance between Layer 0 and Layer 1 where both exist and overlap pad:
    # Solder thickness ~ 80 um, rho ~ 1.5e-7 Ohm*m -> G_per_cell = (h*1e-3)^2 / (1.5e-7 * 80e-6) = 0.208 S (in Ohm), in mOhm: 0.208e-3 S/mOhm? Wait: work in Ohms!
    rs_cu_ohm = rs_cu * 1e-3
    rs_sh_ohm = rs_sh * 1e-3
    g_solder_cell = ((h * 1e-3) ** 2) / (1.5e-7 * 80e-6) # ~0.208 S per 50x50um cell (~83,333 S/mm^2)

    N = 2 * NY * NX
    idx = np.arange(N).reshape(2, NY, NX)
    rows, cols, vals = [], [], []
    def add_edges(a, b, g):
        rows.extend([a, b, a, b]); cols.extend([b, a, a, b]); vals.extend([-g, -g, g, g])

    # Layer 0 (Cu)
    for ax in (0, 1):
        a = idx[0, :-1, :] if ax == 0 else idx[0, :, :-1]
        b_ = idx[0, 1:, :] if ax == 0 else idx[0, :, 1:]
        m = (cu_mask[:-1, :] & cu_mask[1:, :]) if ax == 0 else (cu_mask[:, :-1] & cu_mask[:, 1:])
        add_edges(a[m], b_[m], np.full(int(m.sum()), 1.0 / rs_cu_ohm))

    # Layer 1 (Shunt)
    for ax in (0, 1):
        a = idx[1, :-1, :] if ax == 0 else idx[1, :, :-1]
        b_ = idx[1, 1:, :] if ax == 0 else idx[1, :, 1:]
        m = (sh_mask[:-1, :] & sh_mask[1:, :]) if ax == 0 else (sh_mask[:, :-1] & sh_mask[:, 1:])
        ra = rs_sh_ohm[:-1, :][m] if ax == 0 else rs_sh_ohm[:, :-1][m]
        rb = rs_sh_ohm[1:, :][m] if ax == 0 else rs_sh_ohm[:, 1:][m]
        g = 2.0 / (ra + rb)
        add_edges(a[m], b_[m], g)

    # Solder link
    ov = cu_mask & sh_mask & ((XX <= -0.65) | (XX >= 0.65))
    add_edges(idx[0][ov], idx[1][ov], np.full(int(ov.sum()), g_solder_cell))

    r_arr = np.concatenate([np.atleast_1d(x) for x in rows])
    c_arr = np.concatenate([np.atleast_1d(x) for x in cols])
    v_arr = np.concatenate([np.atleast_1d(x) for x in vals])
    G = sp.csc_matrix((v_arr, (r_arr, c_arr)), shape=(N, N))

    active = np.zeros(N, bool)
    active[idx[0][cu_mask]] = True
    active[idx[1][sh_mask]] = True

    def run_bc(in_mask, out_mask):
        inj = idx[0][in_mask & cu_mask]
        fx = idx[0][out_mask & cu_mask]
        q = np.zeros(N)
        q[inj] = 1.0 / len(inj)
        keep = np.setdiff1d(np.where(active)[0], fx)
        V = np.zeros(N)
        V[keep] = spl.spsolve(G[keep][:, keep].tocsc(), q[keep])
        # Kelvin sense at (-0.65, 0) and (+0.65, 0) on Layer 0
        j0 = np.argmin(np.abs(ys - 0.0))
        i_sp = np.argmin(np.abs(xs - (-0.65)))
        i_sn = np.argmin(np.abs(xs - (+0.65)))
        return float(V[idx[0, j0, i_sp]] - V[idx[0, j0, i_sn]])

    # Standard symmetric test (enter left edge x=-3.75, exit right edge x=+3.75)
    v_sym = run_bc(XX <= -3.70, XX >= 3.70)
    # Actual PCB geometry: FET enters Pad1 from bottom edge (YY >= 1.95, XX in -3.5..-0.8)
    in_pcb = (YY >= 1.94) & (XX >= -3.5) & (XX <= -0.8)
    if gnd_exit == "bottom": # A and B phases: vias below Pad2 (YY >= 1.94)
        out_pcb = (YY >= 1.94) & (XX >= 0.8) & (XX <= 3.75)
    else: # C phase: 6 vias on right edge (XX >= 3.70) + 2 vias on bottom edge
        out_pcb = ((XX >= 3.70) & (np.abs(YY) <= 1.8)) | ((YY >= 1.94) & (XX >= 1.5))
    v_pcb = run_bc(in_pcb, out_pcb)
    return v_sym * 1e3, v_pcb * 1e3

for model_name, rs_e in [("EBW銅電極 (Rs=0.029mOhm/sq)", 0.029), ("全面合金板+めっき (Rs=0.50mOhm/sq)", 0.50)]:
    vs25, vp_ab25 = solve_shunt(rs_e, "bottom", 25.0)
    _, vp_c25 = solve_shunt(rs_e, "right_bottom", 25.0)
    vs100, vp_ab100 = solve_shunt(rs_e, "bottom", 100.0)
    _, vp_c100 = solve_shunt(rs_e, "right_bottom", 100.0)
    print(f"  [{model_name}]")
    print(f"    25C : 対称基準={vs25:.4f}mOhm | A/B相(下入-下出)={vp_ab25:.4f}mOhm ({(vp_ab25/vs25-1)*100:+.2f}%) | C相(下入-右出)={vp_c25:.4f}mOhm ({(vp_c25/vs25-1)*100:+.2f}%)")
    print(f"    100C: 対称基準={vs100:.4f}mOhm | A/B相={vp_ab100:.4f}mOhm (対25C {(vp_ab100/vp_ab25-1)*100:+.2f}%) | C相={vp_c100:.4f}mOhm (対25C {(vp_c100/vp_c25-1)*100:+.2f}%)")
