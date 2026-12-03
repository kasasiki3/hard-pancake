# -*- coding: utf-8 -*-
import os, sys, json, math
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl
import scipy.sparse.csgraph as cg

ROOT = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ"
GRID_PATH = os.path.join(ROOT, "review", "r1203", "work_layout_power", "grid_now01.npz")
d = np.load(GRID_PATH)
m = json.loads(str(d["meta"]))
NET = d["net"]
S = m["S"]
X0, Y0 = m["X0"], m["Y0"]
L, NY, NX = NET.shape
VIAS = d["vias"]
CODE = {v: int(k) for k, v in m["names"].items()}
P = m["parts"]
LN = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]

RHO20 = 1.724e-8
T_CU = [35e-6, 17.5e-6, 17.5e-6, 35e-6]  # 1oz, 0.5oz, 0.5oz, 1oz
ZSEG = [0.23e-3, 1.08e-3, 0.23e-3]       # F-In1, In1-In2, In2-B
TP = 25e-6                                # via plating thickness 25um

print(f"Loaded grid_now01.npz: shape={NET.shape}, S={S}mm, origin=({X0},{Y0}), vias={len(VIAS)}")
# Verify via counts match current pancake.kicad_pcb
for netname in ["GND", "Net-(J1-Pin_2)", "Net-(J2-Pin_1)", "Net-(J3-Pin_1)", "Net-(J4-Pin_1)", "VBUS"]:
    c = CODE[netname]
    cnt = int((VIAS[:, 3] == c).sum())
    print(f"  Grid vias+PTH for {netname:<18s}: {cnt}")

def cellof(x, y):
    return int(round((x - X0) / S - 0.5)), int(round((y - Y0) / S - 0.5))

def box_mask(box, layers=(0,), code=None):
    x0, y0, x1, y1 = box
    i0, j0 = int(np.ceil((x0 - X0) / S - 0.5)), int(np.ceil((y0 - Y0) / S - 0.5))
    i1, j1 = int(np.floor((x1 - X0) / S - 0.5)), int(np.floor((y1 - Y0) / S - 0.5))
    return [(l, j, i) for l in layers for j in range(max(0, j0), min(NY, j1 + 1)) for i in range(max(0, i0), min(NX, i1 + 1)) if code is None or NET[l, j, i] == code]

def pad_cells(ref, nums, layers=(0,)):
    if isinstance(nums, str): nums = (nums,)
    out = []
    for p in P[ref]["pads"]:
        if p["num"] in nums:
            out += box_mask(p["box"], layers, p["code"])
    return out

def build_net(netname, T=20.0, crop=None):
    code = CODE[netname]
    rho = RHO20 * (1 + 0.00393 * (T - 20.0))
    on = (NET == code)
    if crop is not None:
        x0, y0, x1, y1 = crop
        mk = np.zeros_like(on)
        j0, j1 = max(0, int((y0 - Y0) / S)), min(NY, int((y1 - Y0) / S))
        i0, i1 = max(0, int((x0 - X0) / S)), min(NX, int((x1 - X0) / S))
        mk[:, j0:j1, i0:i1] = True
        on &= mk
    idx = -np.ones(on.shape, np.int64)
    n = int(on.sum())
    idx[on] = np.arange(n)
    rows, cols, g = [], [], []
    for l in range(L):
        gs = T_CU[l] / rho
        for ax in (0, 1):
            a = idx[l].take(range(0, on.shape[1 + ax] - 1), axis=ax)
            b = idx[l].take(range(1, on.shape[1 + ax]), axis=ax)
            ok = (a >= 0) & (b >= 0)
            rows.append(a[ok]); cols.append(b[ok]); g.append(np.full(ok.sum(), gs))
    via_edges = [] # (x, y, dr, [(n_top, n_bot, g_seg, k)])
    for x, y, dr, vc in VIAS:
        if int(vc) != code: continue
        i, j = cellof(x, y)
        r = max(0, int(dr / 2 / S))
        ncell = (2 * r + 1) ** 2
        segs = []
        for jj in range(j - r, j + r + 1):
            for ii in range(i - r, i + r + 1):
                if not (0 <= jj < NY and 0 <= ii < NX): continue
                ln = [idx[l, jj, ii] for l in range(L)]
                for k in range(3):
                    if ln[k] >= 0 and ln[k + 1] >= 0:
                        Rv = rho * ZSEG[k] / (np.pi * (dr * 1e-3 + TP) * TP) * ncell
                        gv = 1.0 / Rv
                        rows.append(np.array([ln[k]]))
                        cols.append(np.array([ln[k + 1]]))
                        g.append(np.array([gv]))
                        segs.append((int(ln[k]), int(ln[k + 1]), gv, k))
        if segs:
            via_edges.append((float(x), float(y), float(dr), segs))
    rows = np.concatenate(rows); cols = np.concatenate(cols); g = np.concatenate(g)
    A = sp.coo_matrix((np.concatenate([-g, -g, g, g]),
                       (np.concatenate([rows, cols, rows, cols]),
                        np.concatenate([cols, rows, rows, cols]))), shape=(n, n)).tocsr()
    return dict(A=A, idx=idx, on=on, rho=rho, n=n, code=code, rows=rows, cols=cols, g=g, via_edges=via_edges)

class NetSolver:
    def __init__(self, B, ref_cells):
        self.B = B
        A = B["A"]; idx = B["idx"]; n = B["n"]
        rid = np.array([idx[c] for c in ref_cells if idx[c] >= 0])
        ns, lab = cg.connected_components(sp.coo_matrix((B["g"], (B["rows"], B["cols"])), shape=(n, n)), directed=False)
        keep = np.isin(lab, np.unique(lab[rid]))
        self.ids = np.where(keep)[0]
        self.keep = keep
        self.mp = -np.ones(n, np.int64); self.mp[self.ids] = np.arange(len(self.ids))
        Ak = A[self.ids][:, self.ids].tocsc()
        fixed = np.zeros(len(self.ids), bool); fixed[self.mp[rid]] = True
        self.free = ~fixed
        self.lu = spl.splu(Ak[self.free][:, self.free].tocsc(), permc_spec="MMD_AT_PLUS_A")

    def solve(self, inj_list):
        idx = self.B["idx"]; n = self.B["n"]
        b = np.zeros(n)
        for cells, I in inj_list:
            ids = np.array([idx[c] for c in cells if idx[c] >= 0])
            if len(ids) == 0: raise RuntimeError("inj empty")
            b[ids] += I / len(ids)
        if b[~self.keep].any(): raise RuntimeError("disconnected inj")
        bk = b[self.ids]
        V = np.zeros(len(self.ids))
        V[self.free] = self.lu.solve(bk[self.free])
        Vf = np.full(n, np.nan); Vf[self.ids] = V
        return Vf

def solve_multi(B, ref_cells, inj_list):
    return NetSolver(B, ref_cells).solve(inj_list)

def pad_v(Vf, B, cells):
    v = [Vf[B["idx"][c]] for c in cells if B["idx"][c] >= 0]
    return float(np.mean(v))

def via_currents(B, Vf):
    # Returns list of (max_seg_I, x, y, dr, [I_01, I_12, I_23])
    out = []
    for x, y, dr, segs in B["via_edges"]:
        Ik = [0.0, 0.0, 0.0]
        for a, b, gv, k in segs:
            va, vb = Vf[a], Vf[b]
            if not (np.isnan(va) or np.isnan(vb)):
                Ik[k] += (va - vb) * gv
        mx = max(abs(Ik[0]), abs(Ik[1]), abs(Ik[2]))
        out.append((mx, x, y, dr, Ik))
    out.sort(key=lambda t: -t[0])
    return out

def edge_currents(B, Vf):
    idx = B["idx"]
    Jx = np.zeros(idx.shape); Jy = np.zeros(idx.shape)
    gs = [t / B["rho"] for t in T_CU]
    for l in range(L):
        a = idx[l][:, :-1]; b = idx[l][:, 1:]
        ok = (a >= 0) & (b >= 0)
        va = np.where(ok, Vf[np.where(ok, a, 0)], 0); vb = np.where(ok, Vf[np.where(ok, b, 0)], 0)
        Jx[l][:, :-1] = np.where(ok, (va - vb) * gs[l], 0)
        a = idx[l][:-1, :]; b = idx[l][1:, :]
        ok = (a >= 0) & (b >= 0)
        va = np.where(ok, Vf[np.where(ok, a, 0)], 0); vb = np.where(ok, Vf[np.where(ok, b, 0)], 0)
        Jy[l][:-1, :] = np.where(ok, (va - vb) * gs[l], 0)
    return Jx, Jy

print("\n=== 1. VBUS CROSS-SECTION SCAN (x = 8 to 56 mm, y = 40 to 62 mm) ===")
B_vbus = build_net("VBUS", T=20.0)
min_area = (1e9, 0, [])
for x in np.arange(8.0, 56.5, 0.5):
    i = int(round((x - X0) / S - 0.5))
    j0, j1 = int((40.0 - Y0) / S), int((62.0 - Y0) / S)
    ws = [B_vbus["on"][l][j0:j1, i].sum() * S for l in range(4)]
    area_mm2 = sum(w * t * 1e3 for w, t in zip(ws, T_CU)) # mm * mm
    if area_mm2 < min_area[0]:
        min_area = (area_mm2, x, ws)
    if area_mm2 < 0.25 or x in (10, 15, 20, 25, 30, 35, 40, 45, 50, 54):
        print(f"  x={x:5.1f}: F={ws[0]:4.1f} In1={ws[1]:4.1f} In2={ws[2]:4.1f} B={ws[3]:4.1f} mm | A={area_mm2:.3f} mm2")
print(f"  --> VBUS MIN AREA: x={min_area[1]:.1f}mm, A={min_area[0]:.3f} mm2, widths={[round(w,2) for w in min_area[2]]}")

print("\n=== 2. VBUS DC SOLVE (20C) & VIA CURRENTS ===", flush=True)
j1_p = pad_cells("J1", "1", (0,1,2,3))
sv_vbus = NetSolver(B_vbus, j1_p)
for name, loads in [
    ("Q1 30A (A stall)", [("Q1", 30.0)]),
    ("Q3 30A (B)", [("Q3", 30.0)]),
    ("Q5 30A (735 C 30A)", [("Q5", 30.0)]),
    ("Q5 40A (735 C 40A)", [("Q5", 40.0)]),
    ("3-phase equal 30A total (10A ea)", [("Q1", 10.0), ("Q3", 10.0), ("Q5", 10.0)]),
    ("3-phase equal 40A total (13.3A ea)", [("Q1", 13.33), ("Q3", 13.33), ("Q5", 13.33)]),
]:
    inj = [(pad_cells(q, "5"), -I) for q, I in loads]
    V = sv_vbus.solve(inj)
    drops = [(q, round(-pad_v(V, B_vbus, pad_cells(q, "5"))*1e3, 2)) for q, I in loads]
    Ploss = sum(I * (-pad_v(V, B_vbus, pad_cells(q, "5"))) for q, I in loads)
    vc = [v for v in via_currents(B_vbus, V) if v[3] < 0.5] # exclude J1 PTH
    top3 = [(round(v[0], 2), round(v[1], 1), round(v[2], 1)) for v in vc[:5]]
    # Also check layer split at x=28, 35, 44, 48
    Jx, Jy = edge_currents(B_vbus, V)
    print(f"  {name}: drops(mV)={drops}, loss={Ploss:.2f}W, top5_vias(A,x,y)={top3}")
    if "Q5 30A" in name or "3-phase equal 30A" in name:
        for xx in [12, 20, 26, 28, 34, 38, 44, 48, 52]:
            ii = int(round((xx - X0) / S - 0.5))
            j0, j1 = int((40.0 - Y0) / S), int((62.0 - Y0) / S)
            Is = [round(float(Jx[l][j0:j1, ii].sum()), 2) for l in range(4)]
            ws = [round(float(B_vbus["on"][l][j0:j1, ii].sum()*S), 2) for l in range(4)]
            # Current density A/mm2 on F.Cu
            Jf = (Is[0] / (ws[0] * 0.035)) if ws[0] > 0.05 else 0
            print(f"    x={xx:2d}: I(F,In1,In2,B)={Is} A | W={ws} mm | J_F={Jf:.1f} A/mm2")

print("\n=== 3. GND DC SOLVE (20C, crop x=0..76 y=30..73) & VIA CURRENTS ===", flush=True)
B_gnd = build_net("GND", T=20.0, crop=(0, 30, 76, 73))
q7_s = pad_cells("Q7", ("1","2","3"), (0,))
sv_gnd = NetSolver(B_gnd, q7_s)
for name, loads in [
    ("R11 30A (A)", [("R11", 30.0)]),
    ("R13 30A (B)", [("R13", 30.0)]),
    ("R15 30A (735 C 30A)", [("R15", 30.0)]),
    ("R15 40A (735 C 40A)", [("R15", 40.0)]),
    ("3-phase equal 30A total", [("R11", 10.0), ("R13", 10.0), ("R15", 10.0)]),
    ("3-phase equal 40A total", [("R11", 13.33), ("R13", 13.33), ("R15", 13.33)]),
]:
    inj = [(pad_cells(r, "2"), I) for r, I in loads]
    V = sv_gnd.solve(inj)
    drops = [(r, round(pad_v(V, B_gnd, pad_cells(r, "2"))*1e3, 2)) for r, I in loads]
    Ploss = sum(I * pad_v(V, B_gnd, pad_cells(r, "2")) for r, I in loads)
    vc = [v for v in via_currents(B_gnd, V) if v[3] < 0.5]
    top5 = [(round(v[0], 2), round(v[1], 1), round(v[2], 1)) for v in vc[:5]]
    print(f"  {name}: drops(mV)={drops}, loss={Ploss:.2f}W, top5_vias(A,x,y)={top5}")

print("\n=== 4. BATT- (Net-(J1-Pin_2)) DC SOLVE (20C) & VIA CURRENTS ===")
B_bm = build_net("Net-(J1-Pin_2)", T=20.0)
j1_m = pad_cells("J1", "2", (0,1,2,3))
q7_d = pad_cells("Q7", "5", (0,))
for I in (15.0, 30.0, 40.0):
    V = solve_multi(B_bm, j1_m, [(q7_d, I)])
    dv = pad_v(V, B_bm, q7_d)
    vc = [v for v in via_currents(B_bm, V) if v[3] < 0.5]
    top5 = [(round(v[0], 2), round(v[1], 1), round(v[2], 1)) for v in vc[:5]]
    print(f"  BATT- {I:4.1f}A: R={dv/I*1e3:.3f}mOhm, drop={dv*1e3:.2f}mV, loss={I*dv:.2f}W, top5_vias(A,x,y)={top5}")

print("\n=== 5. PHASE OUTPUTS (SHx) & LOW-SIDE SOURCE->SHUNT (SLx) DC SOLVE (20C, 30A) ===")
for ph, net_sh, qh, ql, jm, net_sl, rsh in [
    ("A", "Net-(J2-Pin_1)", "Q1", "Q2", "J2", "Net-(C45-Pad2)", "R11"),
    ("B", "Net-(J3-Pin_1)", "Q3", "Q4", "J3", "Net-(C46-Pad2)", "R13"),
    ("C", "Net-(J4-Pin_1)", "Q5", "Q6", "J4", "Net-(C47-Pad2)", "R15"),
]:
    B_sh = build_net(net_sh, T=20.0)
    jm_c = pad_cells(jm, "1", (0,1,2,3))
    qh_s = pad_cells(qh, ("1","2","3"), (0,))
    ql_d = pad_cells(ql, "5", (0,))
    V1 = solve_multi(B_sh, jm_c, [(qh_s, 30.0)])
    R_hs = pad_v(V1, B_sh, qh_s) / 30.0 * 1e3
    V2 = solve_multi(B_sh, jm_c, [(ql_d, 30.0)])
    R_ls = pad_v(V2, B_sh, ql_d) / 30.0 * 1e3
    vc1 = [v for v in via_currents(B_sh, V1) if v[3] < 0.5]
    vc2 = [v for v in via_currents(B_sh, V2) if v[3] < 0.5]
    # Also scan minimum width on F.Cu+B.Cu for SHx between y=60 and y=64
    B_sl = build_net(net_sl, T=20.0)
    ql_s = pad_cells(ql, ("1","2","3"), (0,))
    r_1 = pad_cells(rsh, "1", (0,))
    V3 = solve_multi(B_sl, r_1, [(ql_s, 30.0)])
    R_sl = pad_v(V3, B_sl, ql_s) / 30.0 * 1e3
    # Minimum width of SLx between ql_s (y=54.95) and r_1 (y=50.8)
    sl_min_w = 1e9
    sl_min_y = 0
    for y in np.arange(51.0, 54.8, 0.2):
        j = int(round((y - Y0) / S - 0.5))
        w = B_sl["on"][0][j, :].sum() * S
        if w < sl_min_w: sl_min_w = w; sl_min_y = y
    print(f"  Phase {ph}: SH({qh}.S->{jm}) R={R_hs:.3f}mOhm (30A:{R_hs*30:.1f}mV, {R_hs*0.9:.2f}W) | SH({ql}.D->{jm}) R={R_ls:.3f}mOhm (top_via={round(vc2[0][0],2) if vc2 else 0}A)")
    print(f"           SL({ql}.S->{rsh}.1) R={R_sl:.3f}mOhm (30A:{R_sl*30:.1f}mV, {R_sl*0.9:.2f}W), min_F_width={sl_min_w:.2f}mm @ y={sl_min_y:.1f}")
