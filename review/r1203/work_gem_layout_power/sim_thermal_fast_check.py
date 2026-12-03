# -*- coding: utf-8 -*-
"""
Fast thermal verification (reuses joule maps once, uses steady-state solve for continuous ratings
and single transient for 30A peak) comparing:
  - none (no heatsink)
  - plate_orig (thermal_fast.py: x=8..68, y=51..71, 70x25x3mm)
  - plate_real_flat (readme keepout: x=14..65, y=50..62, 51x12x3mm flat)
  - plate_real_8mm (readme keepout: x=14..65, y=50..62, 50x12x8mm finned, same Ga=0.036 W/K as 70x25 flat)
Also reports exact 3D PCB copper temperature at the 2.6mm VBUS neck (27.0, 47.3) and R15 GND via (67.6, 49.2).
"""
import os, sys, time
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl

ROOT = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ"
os.environ["CU_I"] = "18e-6"  # 0.5oz inner layers
sys.argv = [sys.argv[0], ROOT]
sys.path.insert(0, os.path.join(ROOT, "review", "r1130", "work_opus"))
import thermal_cu as TC
T5 = TC.T5

FETS = ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7"]
SCEN = ("stall", "rot50", "dc50", "dc30")

def cu_key(e):
    net, src, snk, _ = e
    return "%s|%s|%s" % (net, ",".join("%s.%s.%.4f" % s for s in src), ",".join("%s.%s" % s for s in snk))

t0 = time.time()
T5.CU_SCALE = 0.7
pf = T5.PKG_FIT["p"]
bd0, m, vias = TC.load_board()
codes = {v: int(k) for k, v in m["names"].items()}
maps = {}
for key in SCEN:
    os.environ["IAMP"] = "30"
    for e in TC.scen(key)["cu"]:
        k = cu_key(e)
        if k not in maps:
            h, r1 = TC.joule_map(bd0, m, vias, codes[e[0]], e[1], e[2])
            maps[k] = h
print(f"Computed {len(maps)} joule maps in {time.time()-t0:.1f}s", flush=True)

def build_bd(hs_mode):
    bd, m_, _ = TC.load_board()
    P = m_["parts"]
    junc = {}
    for q in FETS:
        pad5 = [p for p in P[q]["pads"] if p["num"] == "5"][0]
        junc[q], _ = T5.fet_package(bd, pf, bd.box_cells(0, pad5["box"], pad5["code"]))
    shn = {}
    for r in ("R11", "R13", "R15"):
        n = bd.node(0.03)
        bd.link_many(n, np.concatenate([bd.box_cells(0, p["box"], p["code"]) for p in P[r]["pads"]]), 2.0)
        shn[r] = n
    neck_node = bd.cell(0, 27.0, 47.3)
    r15_via_node = bd.cell(0, 67.6, 49.2)
    if hs_mode != "none":
        KP, TP = 3.0, 0.5e-3
        if hs_mode == "plate_orig":
            x0, y0, x1, y1 = 8, 51, 68, 71
            Cp = 2.43e6 * 70e-3 * 25e-3 * 3e-3
            Ga = 10.0 * 2 * 70e-3 * 25e-3
        elif hs_mode == "plate_real_flat":
            x0, y0, x1, y1 = 14, 50, 65, 62
            Cp = 2.43e6 * 51e-3 * 12e-3 * 3e-3
            Ga = 10.0 * 2 * 51e-3 * 12e-3
        elif hs_mode == "plate_real_8mm":
            x0, y0, x1, y1 = 14, 50, 65, 62
            Cp = 2.43e6 * 50e-3 * 12e-3 * 8e-3 * 0.5
            Ga = 10.0 * (50e-3 * 12e-3 * 6.0) # 0.036 W/K (finned 50x12x8mm, generous)
        Lb = bd.L - 1
        A = (bd.S * 1e-3) ** 2
        i0, i1 = int((x0 - bd.X0) / bd.S), int((x1 - bd.X0) / bd.S) + 1
        j0, j1 = int((y0 - bd.Y0) / bd.S), int((y1 - bd.Y0) / bd.S) + 1
        sel = bd.idx[Lb, j0:j1, i0:i1][bd.net[Lb, j0:j1, i0:i1] > 0].ravel()
        hp = bd.node(Cp); bd.conv[hp] = Ga
        for c in sel:
            bd.link(hp, int(c), KP / TP * A)
    bd.finish()
    probes = [junc[q] for q in FETS] + [neck_node, r15_via_node]
    src_names = FETS + ["R11", "R13", "R15"] + list(maps)
    cols = []
    for q in FETS:
        v = np.zeros(bd.n); v[junc[q]] = 1; cols.append(v)
    for r in ("R11", "R13", "R15"):
        v = np.zeros(bd.n); v[shn[r]] = 1; cols.append(v)
    for k in maps:
        v = np.zeros(bd.n); v[:bd.N] = maps[k]; cols.append(v)
    Q = np.array(cols).T
    return bd, probes, src_names, Q

def steady_R(bd, probes, Q):
    # Solve bd.G @ T = E for steady-state thermal resistance matrix R_ss[src, probe]
    E = np.zeros((bd.n, len(probes)))
    for j, p in enumerate(probes): E[p, j] = 1.0
    lu = spl.splu(bd.G.tocsc(), permc_spec="MMD_AT_PLUS_A", options=dict(SymmetricMode=True))
    T = lu.solve(E)
    return Q.T @ T  # (nsrc, nprobes)

def solve_ss_temp(R_ss, src_names, key, I, ta=40.0):
    os.environ["IAMP"] = repr(float(I))
    sc = TC.scen(key)
    Tfix = np.zeros(R_ss.shape[1])
    for e in sc["cu"]:
        Tfix += e[3] * R_ss[src_names.index(cu_key(e)), :]
    for r, w in sc["shunt"].items():
        Tfix += w * R_ss[src_names.index(r), :]
    a = np.array([sc["fet"].get(q, (0, 0))[0] for q in FETS])
    b = np.array([sc["fet"].get(q, (0, 0))[1] for q in FETS])
    Tj = np.full(7, ta)
    for _ in range(30):
        Pw = a * T5.RDS25 * T5.rds_factor(Tj) + b
        Tall = ta + Tfix + Pw @ R_ss[:7, :]
        Tnew = np.minimum(Tall[:7], 400.0)
        if np.max(np.abs(Tnew - Tj)) < 0.02:
            Tj = Tnew; break
        Tj = Tnew
    return Tall

for mode in ("none", "plate_orig", "plate_real_flat", "plate_real_8mm"):
    t1 = time.time()
    bd, probes, src_names, Q = build_bd(mode)
    R_ss = steady_R(bd, probes, Q)
    print(f"\n==== STEADY-STATE: {mode} ({time.time()-t1:.1f}s) ====", flush=True)
    for key, label in [("stall", "BLDC stall"), ("rot50", "BLDC rot (m=1)"), ("dc30", "735 D=1 (Q5+Q7)"), ("dc50", "735 stall D=0.15")]:
        lo, hi = 5.0, 35.0
        for _ in range(14):
            mid = (lo + hi) / 2
            T = solve_ss_temp(R_ss, src_names, key, mid)
            lo, hi = (mid, hi) if T[:7].max() < 125.0 else (lo, mid)
        T = solve_ss_temp(R_ss, src_names, key, lo)
        hot = FETS[int(np.argmax(T[:7]))]
        print(f"  {label:<18s}: cont(125C)={lo:4.1f}A (hot={hot}, Q1={T[0]:5.1f}, Q5={T[4]:5.1f}, Q7={T[6]:5.1f}, VBUS_neck={T[7]:5.1f}, R15_via={T[8]:5.1f} C)", flush=True)
    # Also check VBUS_neck temp at 18A dc30 and 20A rot50
    for key, I in [("dc30", 15.0), ("dc30", 18.0), ("rot50", 18.0)]:
        T = solve_ss_temp(R_ss, src_names, key, I)
        print(f"    @ {key} {I:4.1f}A steady: maxFET={T[:7].max():5.1f}C ({FETS[int(np.argmax(T[:7]))]}), Q7={T[6]:5.1f}C, VBUS_neck={T[7]:5.1f}C, R15_via={T[8]:5.1f}C", flush=True)
