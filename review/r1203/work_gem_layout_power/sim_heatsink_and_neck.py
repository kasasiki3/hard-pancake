# -*- coding: utf-8 -*-
"""
Verify:
1. Thermal impact of heatsink keepout mismatch:
   - thermal_fast.py assumes x=8..68, y=51..71 (1200mm2, covers Q7 & J2..J4!) + 70x25x3mm plate
   - readme.md says y=50..62 (51x12mm, x=14..65, avoids J2..J4 and J1, leaves Q7 uncovered!)
2. Actual 3D PCB temperature at the 2.6mm F.Cu VBUS neck (x=27.0, y=47.3) under continuous & peak loads.
Does NOT modify any files outside review/r1203/work_gem_layout_power/.
"""
import os, sys, time, math
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl

ROOT = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ"
os.environ["CU_I"] = "18e-6"  # 0.5oz inner layers (decided 2026-12-02)
sys.argv = [sys.argv[0], ROOT]
sys.path.insert(0, os.path.join(ROOT, "review", "r1130", "work_opus"))
import thermal_cu as TC
T5 = TC.T5

FETS = ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7"]
SCEN = ("stall", "rot50", "dc50", "dc30")

def cu_key(e):
    net, src, snk, _ = e
    return "%s|%s|%s" % (net, ",".join("%s.%s.%.4f" % s for s in src), ",".join("%s.%s" % s for s in snk))

def build_model(hs_mode):
    """
    hs_mode:
      'none'        : no heatsink
      'plate_orig'  : thermal_fast.py (x=8..68, y=51..71, 70x25x3mm Al plate)
      'plate_real'  : readme.md keepout (x=14..65, y=50..62, 51x12x8mm Al heatsink, natural conv ~2x surface area for fins or flat)
      'plate_real_flat': readme.md keepout (x=14..65, y=50..62, 51x12x3mm flat Al plate, same 10 W/m2K)
    """
    T5.CU_SCALE = 0.7
    pf = T5.PKG_FIT["p"]
    bd, m, vias = TC.load_board()
    P = m["parts"]
    junc = {}
    for q in FETS:
        pad5 = [p for p in P[q]["pads"] if p["num"] == "5"][0]
        junc[q], _ = T5.fet_package(bd, pf, bd.box_cells(0, pad5["box"], pad5["code"]))
    shn = {}
    for r in ("R11", "R13", "R15"):
        n = bd.node(0.03)
        bd.link_many(n, np.concatenate([bd.box_cells(0, p["box"], p["code"]) for p in P[r]["pads"]]), 2.0)
        shn[r] = n
    # Extra probe: VBUS 2.6mm neck on F.Cu at (27.0, 47.3) and R15 GND vias at (67.6, 49.2)
    neck_node = bd.cell(0, 27.0, 47.3)
    r15_via_node = bd.cell(0, 67.6, 49.2)
    codes = {v: int(k) for k, v in m["names"].items()}
    maps = {}
    for key in SCEN:
        os.environ["IAMP"] = "30"
        for e in TC.scen(key)["cu"]:
            k = cu_key(e)
            if k not in maps:
                h, r1 = TC.joule_map(bd, m, vias, codes[e[0]], e[1], e[2])
                maps[k] = h

    if hs_mode != "none":
        KP, TP = 3.0, 0.5e-3
        if hs_mode == "plate_orig":
            x0, y0, x1, y1 = 8, 51, 68, 71
            Cp = 2.43e6 * 70e-3 * 25e-3 * 3e-3
            Ga = 10.0 * 2 * 70e-3 * 25e-3  # 0.035 W/K
        elif hs_mode == "plate_real_flat":
            x0, y0, x1, y1 = 14, 50, 65, 62
            Cp = 2.43e6 * 51e-3 * 12e-3 * 3e-3
            Ga = 10.0 * 2 * 51e-3 * 12e-3  # 0.0122 W/K
        elif hs_mode == "plate_real_8mm":
            # 50x12x8mm finned heatsink: ~3x surface area -> Ga ~ 0.036 W/K, Cp ~ 50% fill -> 5.8 J/K
            x0, y0, x1, y1 = 14, 50, 65, 62
            Cp = 2.43e6 * 50e-3 * 12e-3 * 8e-3 * 0.5
            Ga = 10.0 * (50e-3 * 12e-3 * 6.0) # generous 6x fin area -> 0.036 W/K (similar to 70x25 flat plate)
        Lb = bd.L - 1
        A = (bd.S * 1e-3) ** 2
        i0, i1 = int((x0 - bd.X0) / bd.S), int((x1 - bd.X0) / bd.S) + 1
        j0, j1 = int((y0 - bd.Y0) / bd.S), int((y1 - bd.Y0) / bd.S) + 1
        sel = bd.idx[Lb, j0:j1, i0:i1][bd.net[Lb, j0:j1, i0:i1] > 0].ravel()
        hp = bd.node(Cp); bd.conv[hp] = Ga
        for c in sel:
            bd.link(hp, int(c), KP / TP * A)
    bd.finish()
    n = bd.n
    probes = [junc[q] for q in FETS] + [neck_node, r15_via_node]
    probe_names = FETS + ["VBUS_NECK", "R15_VIA"]
    src_names = FETS + ["R11", "R13", "R15"] + list(maps)
    cols = []
    for q in FETS:
        v = np.zeros(n); v[junc[q]] = 1; cols.append(v)
    for r in ("R11", "R13", "R15"):
        v = np.zeros(n); v[shn[r]] = 1; cols.append(v)
    for k in maps:
        v = np.zeros(n); v[:bd.N] = maps[k]; cols.append(v)
    Q = np.array(cols).T
    E = np.zeros((n, len(probes)))
    for j, p in enumerate(probes):
        E[p, j] = 1.0
    dts = ((2e-3, .05), (.02, 1), (.1, 10), (1.0, 120), (10.0, 3600))
    T = np.zeros((n, len(probes)))
    t, ts, R = 0.0, [0.0], [np.zeros((len(src_names), len(probes)))]
    for dt, upto in dts:
        lu = spl.splu((bd.G + sp.diags(bd.C / dt)).tocsc(), permc_spec="MMD_AT_PLUS_A", options=dict(SymmetricMode=True))
        while t < upto - 1e-12:
            T = lu.solve(bd.C[:, None] / dt * T + E)
            t += dt
            ts.append(t); R.append(Q.T @ T)
    return dict(t=np.array(ts), R=np.array(R), src=src_names, probes=probe_names)

def sim_scen(mod, key, I, ta=40.0, dt=0.05, tend=3600.0):
    os.environ["IAMP"] = repr(float(I))
    sc = TC.scen(key)
    tg = np.arange(0, tend + dt/2, dt)
    nt = tg.size
    nf = 1 << int(np.ceil(np.log2(2 * nt)))
    nprobes = len(mod["probes"])
    S = np.empty((nt, 7, nprobes))
    for k in range(7):
        for j in range(nprobes):
            S[:, k, j] = np.interp(tg, mod["t"], mod["R"][:, k, j])
    h = np.diff(S, axis=0, prepend=0.0)
    H = np.fft.rfft(h, n=nf, axis=0)

    Rfix = np.zeros((mod["t"].size, nprobes))
    for e in sc["cu"]:
        Rfix += e[3] * mod["R"][:, mod["src"].index(cu_key(e)), :]
    for r, w in sc["shunt"].items():
        Rfix += w * mod["R"][:, mod["src"].index(r), :]
    Tfix = np.array([np.interp(tg, mod["t"], Rfix[:, j]) for j in range(nprobes)]).T

    a = np.array([sc["fet"].get(q, (0, 0))[0] for q in FETS])
    b = np.array([sc["fet"].get(q, (0, 0))[1] for q in FETS])
    Tj = np.full((nt, 7), ta)
    for _ in range(15):
        Pw = a * T5.RDS25 * T5.rds_factor(Tj) + b
        Tall = ta + Tfix + np.fft.irfft(np.einsum("fk,fkj->fj", np.fft.rfft(Pw, n=nf, axis=0), H), n=nf, axis=0)[:nt]
        Tnew = np.minimum(Tall[:, :7], 400.0)
        if np.max(np.abs(Tnew - Tj)) < 0.05:
            Tj = Tnew; break
        Tj = Tnew
    return tg, Tall

def t_cross(t, y, lim):
    k = np.argmax(y >= lim)
    return float("inf") if y[k] < lim else float(t[k])

for mode in ("none", "plate_orig", "plate_real_flat", "plate_real_8mm"):
    t0 = time.time()
    mod = build_model(mode)
    print(f"\n==== MODE: {mode} (built in {time.time()-t0:.1f}s) ====", flush=True)
    for key, label in [("stall", "BLDC stall"), ("rot50", "BLDC rot"), ("dc30", "735 D=1 (Q5+Q7+VBUS)"), ("dc50", "735 stall D=0.15")]:
        # Find continuous current (FET <= 125C at 3600s)
        lo, hi = 5.0, 35.0
        for _ in range(12):
            mid = (lo + hi) / 2
            tg, Tall = sim_scen(mod, key, mid, tend=3600.0, dt=1.0)
            lo, hi = (mid, hi) if Tall[-1, :7].max() < 125.0 else (lo, mid)
        tg, Tall = sim_scen(mod, key, lo, tend=3600.0, dt=1.0)
        hot_q = FETS[int(np.argmax(Tall[-1, :7]))]
        T_q7 = Tall[-1, 6]
        T_neck = Tall[-1, 7]
        T_r15v = Tall[-1, 8]
        # Also 30A peak time to 150C
        tg30, Tall30 = sim_scen(mod, key, 30.0, tend=300.0, dt=0.1)
        y30 = Tall30[:, :7].max(axis=1)
        tc30 = t_cross(tg30, y30, 150.0)
        i30 = int(np.searchsorted(tg30, tc30)) if tc30 < 300 else -1
        hot30 = FETS[int(np.argmax(Tall30[i30, :7]))]
        T_neck_30_3s = np.interp(3.0, tg30, Tall30[:, 7])
        T_neck_30_10s = np.interp(10.0, tg30, Tall30[:, 7])
        print(f"  {label:<22s} | cont={lo:4.1f}A (hot={hot_q}, Q7={T_q7:5.1f}C, VBUS_neck={T_neck:5.1f}C, R15_via={T_r15v:5.1f}C) | 30A->150C: {tc30:5.1f}s ({hot30}), neck@3s/10s={T_neck_30_3s:.0f}/{T_neck_30_10s:.0f}C", flush=True)
