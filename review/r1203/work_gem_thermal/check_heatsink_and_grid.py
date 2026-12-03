import json, math, os, sys
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
os.environ["CU_I"] = "18e-6"
sys.path.insert(0, os.path.join(ROOT, "sim"))
sys.path.insert(0, os.path.join(ROOT, "review", "r1130", "work_opus"))
import thermal_cu as TC
T5 = TC.T5
FETS = ["Q1", "Q2", "Q3", "Q4", "Q5", "Q6", "Q7"]

def build_ss_board(hs_mode):
    """Build steady-state conductance matrix bd.G for different heatsink configurations.
       hs_mode:
         'none': no heatsink
         'model': thermal_fast.py (x=8..68, y=51..71, 70x25x3mm, k=3/0.5mm, NO solder mask)
         'readme_nomask': readme band (x=14..65, y=50..62, 51x12x3mm, k=3/0.5mm, NO solder mask)
         'readme_mask': readme band (x=14..65, y=50..62, 51x12x3mm, pad 0.5mm@3W/mK + 25um mask@0.2W/mK)
         'readme_bigplate_mask': readme band contact (x=14..65, y=50..62) + 70x25x3mm plate + solder mask
    """
    T5.CU_SCALE = 0.7
    bd, m, vias = TC.load_board()
    P = m["parts"]
    pf = T5.PKG_FIT["p"]
    junc = {}
    for q in FETS:
        pad5 = [p for p in P[q]["pads"] if p["num"] == "5"][0]
        junc[q], _ = T5.fet_package(bd, pf, bd.box_cells(0, pad5["box"], pad5["code"]))
    shn = {}
    for r in ("R11", "R13", "R15"):
        n = bd.node(0.03)
        bd.link_many(n, np.concatenate([bd.box_cells(0, p["box"], p["code"]) for p in P[r]["pads"]]), 2.0)
        shn[r] = n
    # Extra probes: C1, C2, C3 pads, J1 pad 2 (BATT-), U2 center
    extra = {
        "C1_p1": bd.cell(0, 31.5, 45.9),
        "C2_p1": bd.cell(0, 48.9, 46.2),
        "C3_p1": bd.cell(0, 66.3, 46.2),
        "J1_p2": bd.cell(0, 7.6, 57.8),
        "U2": bd.cell(0, 44.05, 24.05),
    }

    if hs_mode != "none":
        R_pad = 0.5e-3 / 3.0            # 1.667e-4 m2K/W
        R_mask = 25e-6 / 0.2            # 1.250e-4 m2K/W (25um solder mask, k=0.2 W/mK)
        if hs_mode == "model":
            x0, y0, x1, y1 = 8, 51, 68, 71
            h_if = 1.0 / R_pad
            Ga = 10.0 * 2 * 70e-3 * 25e-3
            Cp = 12.8
        elif hs_mode == "readme_nomask":
            x0, y0, x1, y1 = 14, 50, 65, 62
            h_if = 1.0 / R_pad
            Ga = 10.0 * 2 * 51e-3 * 12e-3
            Cp = 2.43e6 * 51e-3 * 12e-3 * 3e-3
        elif hs_mode == "readme_mask":
            x0, y0, x1, y1 = 14, 50, 65, 62
            h_if = 1.0 / (R_pad + R_mask)
            Ga = 10.0 * 2 * 51e-3 * 12e-3
            Cp = 2.43e6 * 51e-3 * 12e-3 * 3e-3
        elif hs_mode == "readme_bigplate_mask":
            x0, y0, x1, y1 = 14, 50, 65, 62
            h_if = 1.0 / (R_pad + R_mask)
            Ga = 10.0 * 2 * 70e-3 * 25e-3
            Cp = 12.8
        Lb = bd.L - 1
        A = (bd.S * 1e-3) ** 2
        i0, i1 = int((x0 - bd.X0) / bd.S), int((x1 - bd.X0) / bd.S) + 1
        j0, j1 = int((y0 - bd.Y0) / bd.S), int((y1 - bd.Y0) / bd.S) + 1
        # Include ALL cells in contact area (not just copper, though thermal_cu only linked copper; let's check both!)
        sel_cu = bd.idx[Lb, j0:j1, i0:i1][bd.net[Lb, j0:j1, i0:i1] > 0].ravel()
        hp = bd.node(Cp); bd.conv[hp] = Ga
        for c in sel_cu:
            bd.link(hp, int(c), h_if * A)
        print(f"  [{hs_mode}] contact_cu_mm2={sel_cu.size*bd.S**2:.0f}, G_if={sel_cu.size*h_if*A:.2f} W/K, Ga={Ga:.4f} W/K", flush=True)

    bd.finish()
    lu = spl.splu(bd.G.tocsc(), permc_spec="MMD_AT_PLUS_A", options=dict(SymmetricMode=True))
    return bd, m, vias, junc, shn, extra, lu

# Precompute joule maps once on base board
T5.CU_SCALE = 0.7
bd0, m0, vias0 = TC.load_board()
codes0 = {v: int(k) for k, v in m0["names"].items()}
os.environ["IAMP"] = "30"
jmaps = {}
for key in ("stall", "rot50", "dc50", "dc30"):
    for e in TC.scen(key)["cu"]:
        k = (e[0], tuple(e[1]), tuple(e[2]))
        if k not in jmaps:
            h, r1 = TC.joule_map(bd0, m0, vias0, codes0[e[0]], e[1], e[2])
            jmaps[k] = (h, r1)
print("=== COPPER PATH RESISTANCES (20C, 0.5oz inner, 1oz outer) ===")
for k, (h, r1) in jmaps.items():
    print(f"  {k[0]:16s} {k[1][0][0]}->{k[2][0][0]}: {r1*1e3:.3f} mOhm")

def solve_mode(hs_mode):
    bd, m, vias, junc, shn, extra, lu = build_ss_board(hs_mode)
    # Solve steady-state for 1W on each probe by reciprocity
    probe_names = FETS + list(extra.keys())
    probe_idx = [junc[q] for q in FETS] + [extra[k] for k in extra]
    # Solve G * X = E_probes (12 RHS, very fast!)
    E = np.zeros((bd.n, len(probe_idx)))
    for j, pi in enumerate(probe_idx):
        E[pi, j] = 1.0
    X = lu.solve(E)  # X[node, probe] = deltaT at probe per 1W at node

    def eval_ss(fet_ab, cu_list, shunt_dict, ta=40.0, cu_tcr=1.0):
        Tfix = np.zeros(len(probe_idx))
        for k, i2 in cu_list:
            h, _ = jmaps[k]
            Tfix += (i2 * cu_tcr) * (h @ X[:bd.N, :])
        for r, w in shunt_dict.items():
            Tfix += w * X[shn[r], :]
        R_fet = np.array([X[junc[q], :] for q in FETS])  # (7, nprobes)
        a = np.array([fet_ab.get(q, (0.0, 0.0))[0] for q in FETS])
        b = np.array([fet_ab.get(q, (0.0, 0.0))[1] for q in FETS])
        Tj = np.full(7, ta)
        for _ in range(60):
            Pw = a * T5.RDS25 * T5.rds_factor(Tj) + b
            Tall = ta + Tfix + Pw @ R_fet
            Tnew = np.minimum(Tall[:7], 400.0)
            if np.max(np.abs(Tnew - Tj)) < 0.01:
                return Tall
            Tj = Tnew
        return Tall

    def make_std(key, I):
        os.environ["IAMP"] = repr(float(I))
        sc = TC.scen(key)
        cu = [((e[0], tuple(e[1]), tuple(e[2])), e[3]) for e in sc["cu"]]
        return sc["fet"], cu, sc["shunt"]

    def make_dc(I, D):
        VB, FSW = T5.VB, T5.FSW
        psw_i = T5.psw(I) if D < 1.0 else 0.0
        dt_i = (T5.VSD * abs(I) * 2 * T5.TDT * FSW) if D < 1.0 else 0.0
        ibat = I * D
        fet = {"Q5": (I**2 * D, psw_i), "Q6": (I**2 * (1 - D), dt_i), "Q4": (I**2, 0.0), "Q7": (ibat**2, 0.0)}
        os.environ["IAMP"] = "30"
        cu = []
        for e in TC.scen("dc50")["cu"]:
            k = (e[0], tuple(e[1]), tuple(e[2]))
            net, s0 = e[0], e[1][0][0]
            if net == "Net-(J3-Pin_1)" and s0 == "Q4": w = I**2
            elif net == "Net-(C46-Pad2)" and s0 == "Q4": w = I**2
            elif net == "Net-(J4-Pin_1)" and s0 == "Q5": w = I**2 * D
            elif net == "Net-(J4-Pin_1)" and s0 == "Q6": w = I**2 * (1 - D)
            elif net == "Net-(C47-Pad2)" and s0 == "Q6": w = I**2 * (1 - D)
            else: w = ibat**2
            cu.append((k, w))
        sh = {"R13": T5.RSH * I**2, "R15": T5.RSH * I**2 * (1 - D)}
        return fet, cu, sh

    def find_cont(fn):
        lo, hi = 2.0, 40.0
        for _ in range(16):
            mid = (lo + hi) / 2
            T = eval_ss(*fn(mid))
            if T[:7].max() < 125.0: lo = mid
            else: hi = mid
        T = eval_ss(*fn(lo))
        return lo, FETS[int(np.argmax(T[:7]))], T

    for label, fn in [
        ("stall", lambda I: make_std("stall", I)),
        ("rot50", lambda I: make_std("rot50", I)),
        ("735 D=1.00", lambda I: make_std("dc30", I)),
        ("735 D=0.90", lambda I: make_dc(I, 0.90)),
    ]:
        c, q, T = find_cont(fn)
        extras_str = " ".join(f"{k}={T[7+idx]:.0f}C" for idx, k in enumerate(extra.keys()))
        print(f"    {label:11s}: cont={c:5.2f}A ({q}, Q7={T[6]:.0f}C) | {extras_str}", flush=True)

for mode in ("none", "model", "readme_nomask", "readme_mask", "readme_bigplate_mask"):
    print(f"\n=== STEADY-STATE RATING: {mode} ===", flush=True)
    solve_mode(mode)
