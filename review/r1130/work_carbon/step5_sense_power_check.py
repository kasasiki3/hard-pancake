"""Step 5:
1) hp2_*.log から正確な Q7 ターンオン時間 (t_vgs45, t_vgs80) を抽出
2) 実基板 0.2mm ラスタ (thermal_grid_r1130.npz) 上に RLM25 (電極+マンガニン+はんだ層) を直接載せた真の3相ケルビン検出誤差計算
3) 5V降圧 (クローズドループ LMR16006X) の定常リップル・VINスパイク再検証 (LTspice)
4) 過電流保護 (COMP1/2/4 + DAC3) & 過電圧保護 (COMP3 + VBUS_SENSE) の最悪誤差積み上げ計算
5) CAN島 12V素通し配線 (Net-(U10-IN)) と +5V 配線の幅・電流容量・電圧降下チェック
"""
import glob
import json
import math
import os
import re
import subprocess

import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl
from scipy.sparse.csgraph import connected_components

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
LT = os.path.expandvars(r"%LOCALAPPDATA%\Programs\ADI\LTspice\LTspice.exe")

# ------------------------------------------------------------------------------
# 1. hp2_*.log から正確な WHEN 時刻抽出
# ------------------------------------------------------------------------------
print("=== 1. Q7 ホットプラグ・チャタリング時のゲート立ち上がり時間 (正確抽出) ===")
for p in sorted(glob.glob(os.path.join(HERE, "lt_run", "hp2_*.log"))):
    raw = open(p, "rb").read()
    txt = raw.decode("utf-16-le" if b"\0" in raw[:40] else "utf-8", errors="ignore")
    m45 = re.search(r"t_vgs45:.*?at\s+([0-9.eE+-]+)", txt, re.I)
    m80 = re.search(r"t_vgs80:.*?at\s+([0-9.eE+-]+)", txt, re.I)
    t45 = (float(m45.group(1)) - 1e-6)*1e3 if m45 else -1
    t80 = (float(m80.group(1)) - 1e-6)*1e3 if m80 else -1
    print(f"  {os.path.basename(p):24s}: t(Vgs=4.5V) = {t45:6.3f} ms, t(Vgs=8.0V) = {t80:6.3f} ms")

# ------------------------------------------------------------------------------
# 2. 実基板ラスタ + RLM25 シャントシート連成ソルバ
# ------------------------------------------------------------------------------
print("\n=== 2. 実基板 0.2mm ラスタ + RLM25 連成 3相ケルビン誤差解析 ===")
d = np.load(os.path.join(HERE, "thermal_grid_r1130.npz"))
m = json.loads(str(d["meta"]))
NET, VIAS, P = d["net"], d["vias"], m["parts"]
S, X0, Y0 = m["S"], m["X0"], m["Y0"] # S = 0.2mm
L, NY, NX = NET.shape
CODE = {v: int(k) for k, v in m["names"].items()}

def solve_board_with_shunts(rs_elec_mohm=0.029, temp_c=25.0):
    f_cu = 1.0 + 0.00393 * (temp_c - 25.0)
    f_mn = 1.0 + 0.000075 * (temp_c - 25.0)
    sig_cu = 5.8e7 / f_cu
    tcu = [35e-6]*4
    tdi = [0.21e-3, 1.065e-3, 0.21e-3]
    tpl = 20e-6

    # Layer 0..3: PCB copper (SP_A, SP_B, SP_C, and GND all active simultaneously!)
    active_codes = {CODE["GND"], CODE["Net-(C45-Pad2)"], CODE["Net-(C46-Pad2)"], CODE["Net-(C47-Pad2)"]}
    # Add Layer 4: 3 shunt bodies on the same (NY, NX) grid!
    N_pcb = 4 * NY * NX
    N_tot = 5 * NY * NX
    idx = np.arange(N_tot).reshape(5, NY, NX)

    rows, cols, vals = [], [], []
    def add(a, b_, g):
        rows.extend([a, b_, a, b_]); cols.extend([b_, a, a, b_]); vals.extend([-g, -g, g, g])

    # PCB layers
    for l in range(4):
        g_sheet = sig_cu * tcu[l]
        for ax in (1, 2):
            n_ax = NET.shape[ax]
            a = idx[l].take(range(0, n_ax - 1), axis=ax - 1)
            b_ = idx[l].take(range(1, n_ax), axis=ax - 1)
            na = NET[l].take(range(0, n_ax - 1), axis=ax - 1)
            nb = NET[l].take(range(1, n_ax), axis=ax - 1)
            mk = (na == nb) & np.isin(na, list(active_codes))
            add(a[mk], b_[mk], np.full(int(mk.sum()), g_sheet))

    # PCB vias
    for x, y, dr, vc in VIAS:
        if int(vc) not in active_codes:
            continue
        i, j = int((x - X0) / S), int((y - Y0) / S)
        ls = [l for l in range(4) if (NET[l, max(0, j - 1):j + 2, max(0, i - 1):i + 2] == int(vc)).any()]
        for la, lb in zip(ls[:-1], ls[1:]):
            gv = sig_cu * math.pi * dr * tpl / sum(tdi[la:lb])
            add(np.array([idx[la, j, i]]), np.array([idx[lb, j, i]]), np.array([gv]))

    # Shunt bodies on Layer 4
    xs = X0 + (np.arange(NX) + 0.5) * S
    ys = Y0 + (np.arange(NY) + 0.5) * S
    XX, YY = np.meshgrid(xs, ys)

    # Solder conductance per 0.2x0.2mm cell: A = 4e-8 m^2, rho=1.3e-7, t=80e-6 -> G = 4e-8 / 1.04e-11 = 3846 S!
    g_solder = ((S * 1e-3) ** 2) / (1.3e-7 * 80e-6)

    # Calibrate element Rs so a standalone symmetric 4-terminal RLM25 on 0.2mm grid gives 0.5000 mOhm at 25C
    # Center element is |dx| < 0.6mm (6 cells = 1.2mm), width 3.2mm (16 cells).
    rs_elem_ohm = (1.30e-3) * f_mn
    rs_elec_ohm = (rs_elec_mohm * 1e-3) * (f_cu if rs_elec_mohm < 0.1 else f_mn)

    sh_rs = np.zeros((NY, NX))
    for rref in ("R11", "R13", "R15"):
        cx, cy = P[rref]["pos"]
        body = (np.abs(XX - cx) <= 3.2) & (np.abs(YY - cy) <= 1.6)
        elem = (np.abs(XX - cx) < 0.6) & body
        elec = (np.abs(XX - cx) >= 0.6) & body
        sh_rs[elem] = rs_elem_ohm
        sh_rs[elec] = rs_elec_ohm
        # Solder link where shunt electrode overlaps F.Cu pad of R11/R13/R15
        for p in P[rref]["pads"]:
            px0, py0, px1, py1 = p["box"]
            ov = elec & (XX >= px0) & (XX <= px1) & (YY >= py0) & (YY <= py1) & (NET[0] == p["code"])
            add(idx[0][ov], idx[4][ov], np.full(int(ov.sum()), g_solder))

    sh_on = sh_rs > 0
    for ax in (0, 1):
        a = idx[4, :-1, :] if ax == 0 else idx[4, :, :-1]
        b_ = idx[4, 1:, :] if ax == 0 else idx[4, :, 1:]
        m_ = (sh_on[:-1, :] & sh_on[1:, :]) if ax == 0 else (sh_on[:, :-1] & sh_on[:, 1:])
        ra = sh_rs[:-1, :][m_] if ax == 0 else sh_rs[:, :-1][m_]
        rb = sh_rs[1:, :][m_] if ax == 0 else sh_rs[:, 1:][m_]
        add(a[m_], b_[m_], 2.0 / (ra + rb))

    r_arr = np.concatenate([np.atleast_1d(x) for x in rows])
    c_arr = np.concatenate([np.atleast_1d(x) for x in cols])
    v_arr = np.concatenate([np.atleast_1d(x) for x in vals])
    G = sp.csc_matrix((v_arr, (r_arr, c_arr)), shape=(N_tot, N_tot))

    def pad_c(ref, nums, code):
        out = []
        for n in (nums if isinstance(nums, (list, tuple)) else [nums]):
            p = [x for x in P[ref]["pads"] if x["num"] == n and x["code"] == code][0]
            x0, y0, x1, y1 = p["box"]
            j0, j1 = max(0, int((y0 - Y0) / S)), min(NY, int((y1 - Y0) / S) + 1)
            i0, i1 = max(0, int((x0 - X0) / S)), min(NX, int((x1 - X0) / S) + 1)
            sl = idx[0, j0:j1, i0:i1]
            mk = NET[0, j0:j1, i0:i1] == code
            out.append(sl[mk])
        return np.unique(np.concatenate(out))

    q7_s = pad_c("Q7", ("1","2","3"), CODE["GND"])
    _, lab = connected_components(G, directed=False)
    main = lab == lab[q7_s[0]]
    keep = np.setdiff1d(np.where(main)[0], q7_s)
    lu = spl.splu(G[keep][:, keep].tocsc())

    res = {}
    for ph, (rref, qlo, ntp, ntn, spname) in {
        "A": ("R11", "Q2", "NT1", "NT2", "Net-(C45-Pad2)"),
        "B": ("R13", "Q4", "NT3", "NT4", "Net-(C46-Pad2)"),
        "C": ("R15", "Q6", "NT5", "NT6", "Net-(C47-Pad2)")
    }.items():
        src = pad_c(qlo, ("1","2","3"), CODE[spname])
        rhs = np.zeros(N_tot)
        rhs[src] = 1.0 / len(src)
        V = np.zeros(N_tot)
        V[keep] = lu.solve(rhs[keep])
        c_ntp = pad_c(ntp, "2", CODE[spname])
        c_ntn = pad_c(ntn, "2", CODE["GND"])
        res[ph] = float(np.mean(V[c_ntp]) - np.mean(V[c_ntn])) * 1e3 # mOhm

    # Also compute ideal symmetric left-to-right 1D reference on identical 0.2mm grid!
    # Create a single standalone pad1 + shunt + pad2 with uniform outer-edge current injection
    cx, cy = 26.5, 50.8 # R11 geometry, symmetric test
    # Measure symmetric reference using simple 2-layer grid at S=0.2mm
    nx_s, ny_s = 42, 24
    xx_s, yy_s = (np.arange(nx_s) - nx_s/2 + 0.5)*S, (np.arange(ny_s) - ny_s/2 + 0.5)*S
    XXs, YYs = np.meshgrid(xx_s, yy_s)
    p1s = (XXs >= -3.75) & (XXs <= -0.65) & (np.abs(YYs) <= 2.0)
    p2s = (XXs >= 0.65) & (XXs <= 3.75) & (np.abs(YYs) <= 2.0)
    cus = p1s | p2s
    bds = (np.abs(XXs) <= 3.2) & (np.abs(YYs) <= 1.6)
    els = (np.abs(XXs) < 0.6) & bds
    ecs = (np.abs(XXs) >= 0.6) & bds
    rss = np.zeros((ny_s, nx_s)); rss[els] = rs_elem_ohm; rss[ecs] = rs_elec_ohm
    idx_s = np.arange(2*ny_s*nx_s).reshape(2, ny_s, nx_s)
    rs_, cs_, vs_ = [], [], []
    def adds(a, b_, g):
        rs_.extend([a, b_, a, b_]); cs_.extend([b_, a, a, b_]); vs_.extend([-g, -g, g, g])
    for ax in (0, 1):
        a = idx_s[0, :-1, :] if ax == 0 else idx_s[0, :, :-1]
        b_ = idx_s[0, 1:, :] if ax == 0 else idx_s[0, :, 1:]
        m_ = (cus[:-1, :] & cus[1:, :]) if ax == 0 else (cus[:, :-1] & cus[:, 1:])
        adds(a[m_], b_[m_], np.full(int(m_.sum()), sig_cu * 35e-6))
        a1 = idx_s[1, :-1, :] if ax == 0 else idx_s[1, :, :-1]
        b1 = idx_s[1, 1:, :] if ax == 0 else idx_s[1, :, 1:]
        m1 = (bds[:-1, :] & bds[1:, :]) if ax == 0 else (bds[:, :-1] & bds[:, 1:])
        ra = rss[:-1, :][m1] if ax == 0 else rss[:, :-1][m1]
        rb = rss[1:, :][m1] if ax == 0 else rss[:, 1:][m1]
        adds(a1[m1], b1[m1], 2.0 / (ra + rb))
    ovs = cus & ecs
    adds(idx_s[0][ovs], idx_s[1][ovs], np.full(int(ovs.sum()), g_solder))
    Gs = sp.csc_matrix((np.concatenate(vs_), (np.concatenate(rs_), np.concatenate(cs_))), shape=(2*ny_s*nx_s, 2*ny_s*nx_s))
    injs = idx_s[0][p1s & (XXs <= -3.55)]
    fxs  = idx_s[0][p2s & (XXs >= 3.55)]
    _, labs = connected_components(Gs, directed=False)
    ks = np.setdiff1d(np.where(labs == labs[fxs[0]])[0], fxs)
    qs = np.zeros(2*ny_s*nx_s); qs[injs] = 1.0 / len(injs)
    Vs = np.zeros(2*ny_s*nx_s); Vs[ks] = spl.spsolve(Gs[ks][:, ks].tocsc(), qs[ks])
    sp_t = idx_s[0][(np.abs(XXs - (-0.75)) <= 0.15) & (np.abs(YYs) <= 0.25) & p1s]
    sn_t = idx_s[0][(np.abs(XXs - (+0.75)) <= 0.15) & (np.abs(YYs) <= 0.25) & p2s]
    res["SYM"] = float(np.mean(Vs[sp_t]) - np.mean(Vs[sn_t])) * 1e3
    return res

for label, rse in [("EBW銅電極 (Rs=0.029mOhm/sq)", 0.029), ("全面マンガニン板 (Rs=0.80mOhm/sq)", 0.80)]:
    r25 = solve_board_with_shunts(rse, 25.0)
    r100 = solve_board_with_shunts(rse, 100.0)
    sym25 = r25["SYM"]
    print(f"  [{label}] (25C対称4端子基準 = {sym25:.4f} mOhm を 0.500mOhm と規格化):")
    for ph in ("A", "B", "C"):
        err25 = (r25[ph] / sym25 - 1.0) * 100
        drift = (r100[ph] / r25[ph] - 1.0) * 100
        print(f"    {ph}相: 25C実装誤差 = {err25:+.2f}% | 25C->100C温度変化 = {drift:+.2f}%")

# ------------------------------------------------------------------------------
# 3. 5V降圧 クローズドループ検証 (初期インダクタ電流一致 & C14 実配置2.5nH)
# ------------------------------------------------------------------------------
print("\n=== 3. 5V降圧 クローズドループ・定常初期値検証 ===")
BUCK_CL = """* DRV8323R Buck closed-loop / matched IC steady-state check
.param VIN={vin} C14={c14} LLOOP={lloop} ILOAD={iload}
Vin vi 0 {{VIN}}
Rb vi b0 20m
Lb b0 bus 50n Rpar=10
Cblk bus 0 300u Rser=10m
Lc bus c13n 5n Rpar=30
C13 c13n 0 5u Rser=6m
* Path from C13 to C14 (~12mm on VBUS)
Lc14 c13n c14p 6n Rpar=20
C14 c14p g_d3 {{C14}} Rser=4m
* Tight surface loop C14 -> VIN(47) -> SW(45) -> D3 -> g_d3 (~7mm -> 2.5nH)
Lvin c14p vin {{LLOOP}} Rpar=20
Bsw vin sw I=if(V(pwm)>0.5, (V(vin,sw))/0.9, 0)
Dbody sw vin DB
Coss vin sw 80p
Cpin vin g_d3 80p
Lw sw k 1.0n Rpar=50
D3 g_d3 k SS16
Lg g_d3 0 0.6n Rpar=30
L1 sw out 22u Rser=0.10
C18 out 0 10u Rser=5m
Iload out 0 {{ILOAD}}
* Simple voltage+current feedback PWM at 700kHz
Vramp ramp 0 PULSE(0 1 0 1420n 8n 1n 1429n)
Bp pwm 0 V=if((0.20 + 2.5*(5.015 - V(out)) - 0.15*I(L1)) > V(ramp), 1, 0)
.model SS16 D(Is=5u Rs=0.045 Cjo=180p N=1.08 Bv=65)
.model DB D(Is=1n Rs=0.5 Cjo=20p N=1.2)
.ic V(out)=5.015 I(L1)={{ILOAD}} V(c14p)={{VIN}} V(c13n)={{VIN}}
.options reltol=1e-3 abstol=1e-6 vntol=1e-4
.tran 0 60u 40u 0.5n
.meas TRAN vin_pk MAX V(vin)
.meas TRAN vin_min MIN V(vin)
.meas TRAN sw_min MIN V(sw)
.meas TRAN vout_pp PP V(out)
.meas TRAN il1_pk MAX I(L1)
.meas TRAN il1_min MIN I(L1)
.end
"""
for tag, vin, c14, ll, il in [
    ("25V_C14_1u3_0A3", 25.2, "1.3u", "2.5n", 0.30),
    ("25V_C14_0u4_0A6", 25.2, "0.4u", "5.0n", 0.60),
    ("48V_C14_0u25_0A6",48.4, "0.25u","5.0n", 0.60),
    ("10V_C14_1u8_0A6", 10.0, "1.8u", "2.5n", 0.60),
]:
    cir = os.path.join(HERE, "lt_run", "bkcl_" + tag + ".cir")
    open(cir, "w").write(BUCK_CL.format(vin=vin, c14=c14, lloop=ll, iload=il))
    subprocess.run([LT, "-b", cir], timeout=120, creationflags=0x08000000)
    raw = open(cir[:-4] + ".log", "rb").read()
    txt = raw.decode("utf-16-le" if b"\0" in raw[:40] else "utf-8", errors="ignore")
    r = {m.group(1).lower(): float(m.group(2)) for m in re.finditer(r"(?im)^(\w+):.*?=\s*([-+0-9.eE]+)", txt)}
    print(f"  {tag:18s}: VIN={r.get('vin_min',0):5.2f}..{r.get('vin_pk',0):5.2f}V | SW_min={r.get('sw_min',0):5.2f}V | "
          f"IL1={r.get('il1_min',0):4.2f}..{r.get('il1_pk',0):4.2f}A | Vout_pp={r.get('vout_pp',0)*1e3:5.1f}mV")

# ------------------------------------------------------------------------------
# 4. 保護しきい値 (COMP過電流 / COMP3過電圧) の最悪誤差バジェット
# ------------------------------------------------------------------------------
print("\n=== 4. アナログ保護しきい値の最悪誤差積み上げ ===")
# Overvoltage: VBUS -> R1(100k+-1%) / R2(5.6k+-1%) -> PA0 (COMP3_INP)
# Nominal VBUS=30.0V -> V_PA0 = 30.0 * 5.6 / 105.6 = 1.5909V
# Reference = DAC (ratiometric to +3V3 = 3.30V +-2% [RT9013-33GB: 3.234..3.366V])
# STM32G4 COMP offset: -9mV to +3mV (or +-10mV across temp), DAC offset +-5mV
v_nom = 30.0
k_nom = 5.6 / 105.6
v_thr_code = v_nom * k_nom # 1.5909V targeted at nominal 3.3V
k_min = (5.6*0.99) / (100*1.01 + 5.6*0.99)
k_max = (5.6*1.01) / (100*0.99 + 5.6*1.01)
v_dac_min = v_thr_code * 0.98 - 0.005 - 0.009
v_dac_max = v_thr_code * 1.02 + 0.005 + 0.009
vbus_trip_min = v_dac_min / k_max
vbus_trip_max = v_dac_max / k_min
print(f"  VBUS OVP (目標30.0V): 分圧公差+RT9013(±2%)+DAC/COMPオフセット込み -> 実トリップ範囲 {vbus_trip_min:.2f}V 〜 {vbus_trip_max:.2f}V")
print("    ※ 6S満充電 25.2V に対して下限でも 3.2V 以上の余裕あり、上限でも TVS 開始(33.3V)より下で動作可能。")

# Overcurrent: I_target = 50.0A -> V_SOx = V_3V3/2 - I * Rsh * G
# Rsh = 0.5m +-1%, G = 40 +-3% (38.8..41.2), V_3V3 = 3.3V +-2%, COMP+DAC offset +-14mV, CSA drift (e.g. +45C -> 0.45mV input = 18mV output!)
i_nom = 50.0
dv_nom = i_nom * 0.5e-3 * 40.0 # 1.000V drop from V_3V3/2 (which DAC3 tracks ratiometrically!)
# Wait: DAC3 code is set to (0.5 - 1.000/3.300) * 4096 -> so actual delta_V_target = 1.000V * (V_3V3 / 3.300)!
dv_min = 1.000 * 0.98 - 0.014 - 0.018 # with 45C uncalibrated drift
dv_max = 1.000 * 1.02 + 0.014 + 0.018
sens_max = (0.5e-3 * 1.01) * 41.2
sens_min = (0.5e-3 * 0.99) * 38.8
i_trip_min = dv_min / sens_max
i_trip_max = dv_max / sens_min
print(f"  COMP OCP (目標50.0A): Rsh(±1%)+CSA(±3%)+RT9013(±2%)+COMP/DAC誤差+温度ドリフト45℃込み -> 実トリップ範囲 {i_trip_min:.1f}A 〜 {i_trip_max:.1f}A")
