import math, os, sys
import numpy as np

ROOT = os.path.abspath(os.path.join(os.path.dirname(__file__), "..", "..", ".."))
os.environ["CU_I"] = "18e-6"
sys.path.insert(0, os.path.join(ROOT, "sim"))
sys.path.insert(0, os.path.join(ROOT, "review", "r1130", "work_opus"))
import thermal_fast as TF
import thermal_cu as TC
T5 = TC.T5
FETS = TF.FETS

def load_resp(hs):
    d = np.load(os.path.join(ROOT, "sim", "run", "rating", f"resp_{hs}_i18.npz"))
    return d["t"], d["R"], list(d["src"]), list(d["probes"])

def solve_ss(R_end, src_list, fet_ab, cu_list, shunt_dict, ta=40.0, cu_tcr=1.0):
    """Exact steady-state (t=3600s) temperature by fixed-point iteration on 7x7 matrix (milliseconds!)."""
    # R_end shape: (nsrc, nprobes)
    Tfix = np.zeros(R_end.shape[1])
    for k, i2 in cu_list:
        Tfix += (i2 * cu_tcr) * R_end[src_list.index(k), :]
    for r, w in shunt_dict.items():
        Tfix += w * R_end[src_list.index(r), :]
    R_fet = R_end[:7, :]  # (7, nprobes)
    a = np.array([fet_ab.get(q, (0.0, 0.0))[0] for q in FETS])
    b = np.array([fet_ab.get(q, (0.0, 0.0))[1] for q in FETS])
    Tj = np.full(7, ta)
    for _ in range(50):
        Pw = a * T5.RDS25 * T5.rds_factor(Tj) + b
        Tall = ta + Tfix + Pw @ R_fet
        Tnew = np.minimum(Tall[:7], 400.0)
        if np.max(np.abs(Tnew - Tj)) < 0.01:
            return Tall
        Tj = Tnew
    return Tall

def run_trans(M, fet_ab, cu_list, shunt_dict, ta=40.0, cu_tcr=1.0, iters=20):
    t, nt, nf = M.t, M.t.size, M.nf
    Rfix = np.zeros((M.tc.size, len(M.probes)))
    for k, i2 in cu_list:
        Rfix += (i2 * cu_tcr) * M.R[:, M.src.index(k), :]
    for r, w in shunt_dict.items():
        Rfix += w * M.R[:, M.src.index(r), :]
    Sfix = np.array([np.interp(t, M.tc, Rfix[:, j]) for j in range(len(M.probes))]).T
    a = np.array([fet_ab.get(q, (0.0, 0.0))[0] for q in FETS])
    b = np.array([fet_ab.get(q, (0.0, 0.0))[1] for q in FETS])
    Tj = np.full((nt, 7), ta)
    for _ in range(iters):
        Pw = a * T5.RDS25 * T5.rds_factor(Tj) + b
        Tall = ta + Sfix + np.fft.irfft(np.einsum("fk,fkj->fj", np.fft.rfft(Pw, n=nf, axis=0), M.H), n=nf, axis=0)[:nt]
        Tnew = np.minimum(Tall[:, :7], 400.0)
        if np.max(np.abs(Tnew - Tj)) < 0.05:
            Tj = Tnew
            break
        Tj = Tnew
    return t, Tall

os.environ["IAMP"] = "30"
SC_DC_REF = TC.scen("dc50")
SC_ST_REF = TC.scen("stall")

def dc_scen(I, D, fsw=20e3, rev=False, sw_scale=1.0):
    VB = T5.VB
    psw_i = (0.5 * VB * abs(I) * (T5.TON + T5.TOFF) * fsw * sw_scale + T5.QRR * VB * fsw + T5.COSS * VB * VB * fsw) if D < 1.0 else 0.0
    dt_i = (T5.VSD * abs(I) * 2 * T5.TDT * fsw) if D < 1.0 else 0.0
    ibat = I * D
    if not rev:
        fet = {"Q5": (I**2 * D, psw_i), "Q6": (I**2 * (1 - D), dt_i), "Q4": (I**2, 0.0), "Q7": (ibat**2, 0.0)}
        cu_map = {}
        for e in SC_DC_REF["cu"]:
            k = TF.cu_key(e)
            net, s0 = e[0], e[1][0][0]
            if net == "Net-(J3-Pin_1)" and s0 == "Q4": cu_map[k] = I**2
            elif net == "Net-(C46-Pad2)" and s0 == "Q4": cu_map[k] = I**2
            elif net == "Net-(J4-Pin_1)" and s0 == "Q5": cu_map[k] = I**2 * D
            elif net == "Net-(J4-Pin_1)" and s0 == "Q6": cu_map[k] = I**2 * (1 - D)
            elif net == "Net-(C47-Pad2)" and s0 == "Q6": cu_map[k] = I**2 * (1 - D)
            elif net in ("Net-(J1-Pin_2)", "GND", "VBUS"): cu_map[k] = ibat**2
        shunt = {"R13": T5.RSH * I**2, "R15": T5.RSH * I**2 * (1 - D)}
    else:
        fet = {"Q3": (I**2 * D, psw_i), "Q4": (I**2 * (1 - D), dt_i), "Q6": (I**2, 0.0), "Q7": (ibat**2, 0.0)}
        cu_map = {}
        for e in SC_ST_REF["cu"]:
            k = TF.cu_key(e)
            net, s0 = e[0], e[1][0][0]
            if net == "Net-(J4-Pin_1)" and s0 == "Q6": cu_map[k] = I**2
            elif net == "Net-(C47-Pad2)" and s0 == "Q6": cu_map[k] = I**2
            elif net == "Net-(J3-Pin_1)" and s0 == "Q3": cu_map[k] = I**2 * D
            elif net == "Net-(J3-Pin_1)" and s0 == "Q4": cu_map[k] = I**2 * (1 - D)
            elif net == "Net-(C46-Pad2)" and s0 == "Q4": cu_map[k] = I**2 * (1 - D)
        for e in SC_DC_REF["cu"]:
            k = TF.cu_key(e)
            if e[0] in ("Net-(J1-Pin_2)", "GND", "VBUS"):
                cu_map[k] = ibat**2
        shunt = {"R15": T5.RSH * I**2, "R13": T5.RSH * I**2 * (1 - D)}
    return fet, list(cu_map.items()), shunt

def std_scen(key, I, fsw=20e3, sw_scale=1.0):
    os.environ["IAMP"] = repr(float(I))
    sc = TC.scen(key)
    fet = {q: (a, b * (fsw / 20e3) * sw_scale) for q, (a, b) in sc["fet"].items()}
    cu = [(TF.cu_key(e), e[3]) for e in sc["cu"]]
    return fet, cu, sc["shunt"]

def find_cont_ss(R_end, src_list, scen_fn, lim=125.0, cu_tcr=1.0):
    lo, hi = 2.0, 40.0
    for _ in range(16):
        mid = (lo + hi) / 2
        fet, cu, sh = scen_fn(mid)
        T = solve_ss(R_end, src_list, fet, cu, sh, cu_tcr=cu_tcr)
        if T[:7].max() < lim: lo = mid
        else: hi = mid
    fet, cu, sh = scen_fn(lo)
    T = solve_ss(R_end, src_list, fet, cu, sh, cu_tcr=cu_tcr)
    return lo, FETS[int(np.argmax(T[:7]))], T

tc_n, R_n, src_n, pr_n = load_resp("none")
tc_p, R_p, src_p, pr_p = load_resp("plate")
M_none = TF.Model("none", dt=0.02, tend=60.0)
M_plate = TF.Model("plate", dt=0.02, tend=60.0)

print("=== 0. SELF-CHECK vs README (20kHz, 0.5oz, Ta=40C, t=3600s) ===", flush=True)
for hs_name, R_end, src_l, M in (("none", R_n[-1], src_n, M_none), ("plate(model)", R_p[-1], src_p, M_plate)):
    for key in ("stall", "rot50", "dc30"):
        c, q, T = find_cont_ss(R_end, src_l, lambda I, k=key: std_scen(k, I))
        f30, cu30, sh30 = std_scen(key, 30.0)
        t30, T30 = run_trans(M, f30, cu30, sh30)
        y30 = T30[:, :7].max(1)
        print(f"  {hs_name:12s} {key:6s}: cont={c:5.2f}A ({q}) | 30A T@3s={np.interp(3.0,t30,y30):5.1f}C t150={TF.t_cross(t30,y30,150):5.1f}s")

print("\n=== 1. BRUSHED 735 DUTY SWEEP (20kHz, 0.5oz, Ta=40C) ===", flush=True)
for hs_name, R_end, src_l, M in (("none", R_n[-1], src_n, M_none), ("plate(model)", R_p[-1], src_p, M_plate)):
    print(f"-- {hs_name} --")
    for D in (0.15, 0.50, 0.70, 0.80, 0.85, 0.90, 0.94, 0.95, 1.00):
        cont, qm, _ = find_cont_ss(R_end, src_l, lambda I, D=D: dc_scen(I, D))
        fet30, cu30, sh30 = dc_scen(30.0, D)
        t30, T30 = run_trans(M, fet30, cu30, sh30)
        y30 = T30[:, :7].max(1)
        t150 = TF.t_cross(t30, y30, 150.0)
        T3s = float(np.interp(3.0, t30, y30))
        q30 = FETS[int(np.argmax(T30[int(round(3.0/0.02)), :7]))]
        cap_lim = 9.0 / math.sqrt(D*(1-D)) if 0 < D < 1 else 999.0
        print(f"  D={D:4.2f}: cont={cont:4.1f}A ({qm}), cap_lim={cap_lim:5.1f}A | 30A: T@3s={T3s:5.1f}C ({q30}), t150={t150:5.1f}s")

print("\n=== 2. BRUSHED 735 REVERSE (PWM on B, C-low always ON, none) ===", flush=True)
for D in (0.50, 0.80, 0.90, 0.94):
    cont, qm, _ = find_cont_ss(R_n[-1], src_n, lambda I, D=D: dc_scen(I, D, rev=True))
    fet30, cu30, sh30 = dc_scen(30.0, D, rev=True)
    t30, T30 = run_trans(M_none, fet30, cu30, sh30)
    y30 = T30[:, :7].max(1)
    print(f"  rev D={D:4.2f}: cont={cont:4.1f}A ({qm}) | 30A: T@3s={float(np.interp(3.0,t30,y30)):5.1f}C, t150={TF.t_cross(t30,y30,150.0):5.1f}s")

print("\n=== 3. COPPER TCR EFFECT (Cu +35% at ~110C vs 20C baseline, none, 20kHz) ===", flush=True)
for key in ("stall", "rot50", "dc30"):
    c1, q1, _ = find_cont_ss(R_n[-1], src_n, lambda I, k=key: std_scen(k, I), cu_tcr=1.0)
    c2, q2, _ = find_cont_ss(R_n[-1], src_n, lambda I, k=key: std_scen(k, I), cu_tcr=1.35)
    f30, cu30, sh30 = std_scen(key, 30.0)
    t1, T1 = run_trans(M_none, f30, cu30, sh30, cu_tcr=1.0)
    t2, T2 = run_trans(M_none, f30, cu30, sh30, cu_tcr=1.35)
    print(f"  {key:6s}: cont {c1:.2f}A({q1}) -> {c2:.2f}A({q2}) (diff {c2-c1:+.2f}A) | 30A t150: {TF.t_cross(t1,T1[:,:7].max(1),150):.1f}s -> {TF.t_cross(t2,T2[:,:7].max(1),150):.1f}s")

print("\n=== 4. 40kHz PWM EFFECT (none & plate, 0.5oz) ===", flush=True)
for hs_name, R_end, src_l, M in (("none", R_n[-1], src_n, M_none), ("plate(model)", R_p[-1], src_p, M_plate)):
    print(f"-- {hs_name} @40kHz --")
    for key in ("stall", "rot50"):
        c, q, _ = find_cont_ss(R_end, src_l, lambda I, k=key: std_scen(k, I, fsw=40e3))
        f30, cu30, sh30 = std_scen(key, 30.0, fsw=40e3)
        t, T = run_trans(M, f30, cu30, sh30)
        y = T[:, :7].max(1)
        print(f"  {key:6s}: cont={c:4.1f}A ({q}) | 30A: T@3s={float(np.interp(3.0,t,y)):5.1f}C, t150={TF.t_cross(t,y,150.0):5.1f}s")
    c, q, _ = find_cont_ss(R_end, src_l, lambda I: dc_scen(I, 0.85, fsw=40e3))
    f30, cu30, sh30 = dc_scen(30.0, 0.85, fsw=40e3)
    t, T = run_trans(M, f30, cu30, sh30)
    y = T[:, :7].max(1)
    print(f"  735 D=0.85: cont={c:4.1f}A ({q}) | 30A: T@3s={float(np.interp(3.0,t,y)):5.1f}C, t150={TF.t_cross(t,y,150.0):5.1f}s")
