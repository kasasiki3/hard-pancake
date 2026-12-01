import os
import re
import math
import subprocess

ROOT = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ"
WORK = os.path.join(ROOT, "review", "r1130", "work_carbon")
LT_DIR = os.path.join(WORK, "lt_run")
os.makedirs(LT_DIR, exist_ok=True)
LTSPICE = os.path.expandvars(r"%LOCALAPPDATA%\Programs\ADI\LTspice\LTspice.exe")

def run_lt(name, netlist):
    cir = os.path.join(LT_DIR, f"{name}.cir")
    log = os.path.join(LT_DIR, f"{name}.log")
    for ext in (".log", ".raw", ".op.raw"):
        p = os.path.join(LT_DIR, f"{name}{ext}")
        if os.path.exists(p):
            os.remove(p)
    with open(cir, "w", encoding="ascii", errors="ignore") as f:
        f.write(netlist)
    subprocess.run([LTSPICE, "-b", cir], check=False, timeout=90)
    txt = ""
    if os.path.exists(log):
        with open(log, "r", encoding="utf-8", errors="ignore") as f:
            txt = f.read()
    meas = {}
    for line in txt.splitlines():
        m = re.match(r"^\s*([a-zA-Z0-9_]+)\s*:\s*.*?=\s*([-+0-9.eE]+)", line)
        if m:
            try:
                meas[m.group(1).lower()] = float(m.group(2))
            except ValueError:
                pass
    return meas, txt

lines = []

# ==============================================================================
# 1. 5V降圧 (実基板距離: C14<->U2.47=3.25mm => L_loop=2.2nH, tr/tf=5ns スイッチ)
# ==============================================================================
lines.append("=== 1. 5V降圧 実配線インダクタンス(Lloop=2.2nH) & 現実的遷移時間(tr/tf=5ns) 検証 ===")
for name, vin, c14_u, iload in [
    ("buckR_25V_1u3_0A2",  25.2, 1.30, 0.20),
    ("buckR_25V_0u5_0A6",  25.2, 0.50, 0.60),
    ("buckR_48V_0u25_0A6", 48.4, 0.25, 0.60),
    ("buckR_10V_1u8_0A6",  10.0, 1.80, 0.60),
]:
    # Duty cycle steady state: D = (5.02 + Vf(0.42) + iload*0.18) / (vin - iload*0.9 + Vf(0.42))
    d_est = min(0.92, max(0.08, (5.02 + 0.42 + iload * 0.18) / (vin - iload * 0.9 + 0.42)))
    ton_ns = d_est * (1e9 / 750e3)
    per_ns = 1e9 / 750e3
    cir = f"""* Buck realistic switching tr/tf=5ns & PCB L (closed-loop)
.param VIN0={vin}
Vbus vbus 0 {vin}
* C13(4.7uF->2.5uF eff) at 10mm from C14: Lbus=4.5nH, Rbus=5m
Lbus vbus n_c14 4.5n Rser=5m
C13 vbus 0 2.5u Rser=8m Lser=1.2n
* C14 (1210 2.2uF 100V CCTC) -> U2.47 (3.25mm over In1 GND plane => L=1.5nH + ESL=0.8nH)
C14 n_c14 0 {c14_u}u Rser=8m Lser=0.8n
Lvin n_c14 vin_pin 1.5n Rser=3m
* PWM closed-loop ramp + error amplifier + 5ns gate RC
Vramp ramp 0 PULSE(0 1 0 1.32u 13n 1n 1.3333u)
Bcmd cmd_raw 0 V=if(limit(0.05, 0.92, (5.02 - V(vout))*8.0 + {(5.45/vin):.3f}) > V(ramp), 5, 0)
Rg_rc cmd_raw g_drv 50
Cg_rc g_drv 0 100p
S1 vin_pin sw g_drv 0 SWMOD
.model SWMOD SW(Ron=0.9 Roff=1Meg Vt=2.5 Vh=-1.2)
Cpar sw 0 45p
* Catch diode D3 SS16 (SMA, distance 3.25mm from C14 GND)
Ld3 gnd_d3 d3_a 1.8n Rser=3m
Vgnd3 0 gnd_d3 0
D3 d3_a sw D_SS16
.model D_SS16 D(Is=2u N=1.08 Rs=0.075 Cjo=110p Vj=0.45 M=0.48 TT=2n)
* L1 22uH SWPA6045S + C18 22uF (eff 11uF at 5V)
L1 sw vout 22u Rser=0.175 Cpar=8p
C18 vout 0 11u Rser=6m Lser=1.0n
Iload vout 0 {iload}
.ic V(vout)=5.02 I(L1)={iload}
.tran 0 120u 95u 0.5n
.meas TRAN vin_max MAX V(vin_pin)
.meas TRAN vin_min MIN V(vin_pin)
.meas TRAN sw_min MIN V(sw)
.meas TRAN il1_max MAX I(L1)
.meas TRAN vout_pp PP V(vout)
.meas TRAN p_sw AVG V(vin_pin,sw)*I(S1)
.meas TRAN p_d3 AVG (-V(sw))*I(D3)
.end
"""
    m, _ = run_lt(name, cir)
    lines.append(
        f"  {name:20s}: VIN={m.get('vin_min',0):5.2f}..{m.get('vin_max',0):5.2f}V | "
        f"SW_min={m.get('sw_min',0):6.2f}V | IL1_pk={m.get('il1_max',0):4.2f}A | "
        f"Vout_pp={m.get('vout_pp',0)*1e3:5.1f}mV | P_IC_sw={m.get('p_sw',0)*1e3:5.1f}mW | P_D3={m.get('p_d3',0)*1e3:5.1f}mW"
    )

# ==============================================================================
# 2. スナバ抵抗 R31~R36 (2.2R 1206) の1周期損失エネルギー積分 (20kHz / 40kHz)
# ==============================================================================
lines.append("\n=== 2. スナバ抵抗 R31~R36 (2.2ohm 1206) の実効消費電力検証 ===")
for name, vbus, iload, idrv_up, idrv_dn in [
    ("snubP_25V_6A_75k",   25.2,  6.0, 0.06, 0.12),
    ("snubP_25V_20A_75k",  25.2, 20.0, 0.06, 0.12),
    ("snubP_25V_50A_75k",  25.2, 50.0, 0.06, 0.12),
    ("snubP_28V_50A_75k",  28.0, 50.0, 0.06, 0.12),
    ("snubP_25V_50A_18k",  25.2, 50.0, 0.03, 0.06),
]:
    cir = f"""* Snubber resistor energy per full PWM cycle (turn-on + turn-off)
Vbus vbus 0 {vbus}
Cesr vbus 0 300u Rser=10m Lser=3n
Cmlcc vbus sp 2.0u Rser=3m Lser=0.8n
Ldh vbus dh 1.0n Rser=0.4m
X1 dh gh sh sh FET5C628
Rsn1 dh n_sn1 2.2
Lsn1 n_sn1 sh_sn1 0.8n
Csn1 sh_sn1 sh 2.2n Rser=0.05
Lsh sh dl 0.6n Rser=0.2m
X2 dl gl sl sl FET5C628
Rsn2 dl n_sn2 2.2
Lsn2 n_sn2 sl_sn2 0.8n
Csn2 sl_sn2 sl 2.2n Rser=0.05
Lsl sl sp 0.5n Rser=0.2m
Lshunt sp 0 0.8n Rser=0.5m
Iload sh 0 {iload}

* Full PWM cycle: LS ON (0..1u) -> Deadtime (1u..1.5u) -> HS ON (1.5u..4.5u) -> Deadtime (4.5u..5.0u) -> LS ON (5.0u..7.0u)
Vgh_cmd c_gh 0 PULSE(0 1 1.5u 5n 5n 3.0u 10u)
Vgl_cmd c_gl 0 PULSE(1 0 1.0u 5n 5n 4.0u 10u)
Bgh sh gh I=if(V(c_gh)>0.5, {idrv_up}*tanh((11.0-V(gh,sh))/0.8), -{idrv_dn}*tanh(V(gh,sh)/0.8)) - if(V(c_gh)<0.5, V(gh,sh)/90, 0)
Bgl 0 gl I=if(V(c_gl)>0.5, {idrv_up}*tanh((11.0-V(gl))/0.8), -{idrv_dn}*tanh(V(gl)/0.8)) - if(V(c_gl)<0.5, V(gl)/90, 0)
Dgl 0 gl D_RB160

.subckt FET5C628 d g s sub
Lg g gi 1.2n Rser=1.3
Ld d di 0.4n Rser=0.2m
Ls s si 0.5n Rser=0.2m
Mcore di gi si si NMOS_CORE
Cgs_p gi si 2100p
Dbody si di DBODY
Cgd_nl di gi Q=if(x<0, 850p*x, 65p*x + 785p*2.5*ln(1+x/2.5))
Cds_nl di si Q=if(x<0, 3200p*x, 450p*x + 2750p*10.0*ln(1+x/10.0))
.ends
.model NMOS_CORE NMOS(Level=1 Vto=1.55 Kp=260 Rd=0.8m Rs=0.4m)
.model DBODY D(Is=2n Rs=1.1m N=1.05 BV=65 IBV=1m TT=14n)
.model D_RB160 D(Is=350n N=1.04 Rs=0.14 Cjo=95p Vj=0.38 M=0.42 TT=1n)

* Integrator capacitors for exact resistor energy
Behs 0 e_hs I=if(time>0.8u, V(dh,n_sn1)*V(dh,n_sn1)/2.2, 0)
Cehs e_hs 0 1
Rehs e_hs 0 1G
Bels 0 e_ls I=if(time>0.8u, V(dl,n_sn2)*V(dl,n_sn2)/2.2, 0)
Cels e_ls 0 1
Rels e_ls 0 1G
.ic V(e_hs)=0 V(e_ls)=0
.tran 0 7.0u 0 0.5n
.meas TRAN e_r_hs MAX V(e_hs)
.meas TRAN e_r_ls MAX V(e_ls)
.end
"""
    m, _ = run_lt(name, cir)
    eh = m.get("e_r_hs", 0.0) # Joules per cycle
    el = m.get("e_r_ls", 0.0)
    lines.append(
        f"  {name:20s}: E_HS={eh*1e6:5.2f}uJ, E_LS={el*1e6:5.2f}uJ | "
        f"@20kHz: P_HS={eh*20e3*1e3:5.1f}mW, P_LS={el*20e3*1e3:5.1f}mW | "
        f"@40kHz: P_HS={eh*40e3*1e3:5.1f}mW, P_LS={el*40e3*1e3:5.1f}mW"
    )

# ==============================================================================
# 3. ハイブリッド電解 C1~C3 & MLCC リップル電流分担 (実基板 VBUS 細首 3.18mOhm 反映)
# ==============================================================================
lines.append("\n=== 3. ハイブリッド電解 C1/C2/C3 リップル電流分担 (VBUS細首 3.18mOhm・配線L込み) ===")
for name, mode, imot, fsw_khz, duty_or_m in [
    ("cap_DC_6A_20k_D05",    "DC_BC",   6.0, 20.0, 0.50),
    ("cap_DC_6A_10k_D05",    "DC_BC",   6.0, 10.0, 0.50),
    ("cap_DC_15A_20k_D05",   "DC_BC",  15.0, 20.0, 0.50),
    ("cap_DC_15A_10k_D05",   "DC_BC",  15.0, 10.0, 0.50),
    ("cap_DC_50A_20k_D05",   "DC_BC",  50.0, 20.0, 0.50),
    ("cap_FOC_6Arms_20k",    "FOC3",    8.49, 20.0, 0.61), # 6A rms = 8.49A pk
    ("cap_FOC_10Arms_20k",   "FOC3",   14.14, 20.0, 0.61), # 10A rms = 14.14A pk
    ("cap_FOC_15Arms_20k",   "FOC3",   21.21, 20.0, 0.61), # 15A rms = 21.21A pk
    ("cap_FOC_15Arms_40k",   "FOC3",   21.21, 40.0, 0.61),
    ("cap_FOC_35Arms_20k",   "FOC3",   50.00, 20.0, 0.61), # 50A pk = 35.4A rms
]:
    per_us = 1e3 / fsw_khz
    # Battery + XT60 + 40cm 12AWG cable (L=0.8uH, R=15mOhm + Batt Rint=15mOhm)
    if mode == "DC_BC":
        ton_us = duty_or_m * per_us
        load_src = f"""
I_A bus_A 0 0
I_B bus_B 0 0
I_C bus_C gnd_C PULSE(0 {imot} 0 20n 20n {ton_us:.3f}u {per_us:.3f}u)
"""
    else:
        # 3-phase center-aligned SVPWM at electrical angle theta=15 deg, worst-case M=0.61, cos(phi)=0.9
        # Ia = +0.966*Ip, Ib = -0.259*Ip, Ic = -0.707*Ip
        ia, ib, ic = 0.966 * imot, -0.259 * imot, -0.707 * imot
        m_mod = duty_or_m
        da = 0.5 + 0.5 * m_mod * 0.866
        db = 0.5 + 0.5 * m_mod * (-0.0)
        dc = 0.5 + 0.5 * m_mod * (-0.866)
        ta, tb, tc = da * per_us, db * per_us, dc * per_us
        dly_a, dly_b, dly_c = (per_us - ta)/2, (per_us - tb)/2, (per_us - tc)/2
        load_src = f"""
I_A bus_A gnd_A PULSE(0 {ia:.3f} {dly_a:.3f}u 20n 20n {ta:.3f}u {per_us:.3f}u)
I_B bus_B gnd_B PULSE(0 {ib:.3f} {dly_b:.3f}u 20n 20n {tb:.3f}u {per_us:.3f}u)
I_C bus_C gnd_C PULSE(0 {ic:.3f} {dly_c:.3f}u 20n 20n {tc:.3f}u {per_us:.3f}u)
"""
    tstop_us = per_us * 25
    tmeas_us = per_us * 15
    cir = f"""* Input capacitor ripple sharing
Vbat bat_p 0 25.2
Lbat bat_p j1_p 0.8u Rser=30m
Rq7 j1_m 0 2.4m
* PCB VBUS network (from dc_grid_r1130.py: J1->A=0.32m, A->B neck=3.18m, B->C=0.20m)
Rv_j1a j1_p bus_A 0.32m
Lv_j1a bus_A bus_A2 0.5n Rser=0.01m
Rv_ab bus_A2 bus_B0 3.18m
Lv_ab bus_B0 bus_B 4.5n Rser=0.01m
Rv_bc bus_B bus_C0 0.20m
Lv_bc bus_C0 bus_C 1.2n Rser=0.01m
* PCB GND network (Q7.S=j1_m: A=0.97m, B=0.98m, C=1.29m)
Rg_j1a gnd_A j1_m 0.97m
Rg_ab gnd_B gnd_A 0.15m
Rg_bc gnd_C gnd_B 0.31m
* Electrolytic C1 (at A), C2 (at B), C3 (at C): 100uF, ESR=30mOhm, ESL=8nH
C1 bus_A gnd_A 100u Rser=30m Lser=8n
C2 bus_B gnd_B 100u Rser=30m Lser=8n
C3 bus_C gnd_C 100u Rser=30m Lser=8n
* Ceramic bank per phase (10uF+2.2uF+1uFx2 => ~6.5uF effective @25V, ESR=3m, ESL=1n)
CmA bus_A gnd_A 6.5u Rser=3m Lser=1n
CmB bus_B gnd_B 6.5u Rser=3m Lser=1n
CmC bus_C gnd_C 6.5u Rser=3m Lser=1n
{load_src}
.tran 0 {tstop_us:.1f}u {tmeas_us:.1f}u 100n
.meas TRAN ic1_rms RMS I(C1)
.meas TRAN ic2_rms RMS I(C2)
.meas TRAN ic3_rms RMS I(C3)
.meas TRAN imlcc_rms RMS (I(CmA)+I(CmB)+I(CmC))
.meas TRAN vrip_c PP V(bus_C,gnd_C)
.end
"""
    m, _ = run_lt(name, cir)
    c1r, c2r, c3r = m.get("ic1_rms", 0), m.get("ic2_rms", 0), m.get("ic3_rms", 0)
    coeff = 0.40 if fsw_khz <= 10.0 and mode == "DC_BC" else 0.70
    lim_1cap = 1.40 * coeff
    lines.append(
        f"  {name:20s}: C1={c1r:4.2f}A, C2={c2r:4.2f}A, C3={c3r:4.2f}A (1個上限={lim_1cap:.2f}A) | "
        f"MLCC計={m.get('imlcc_rms',0):4.2f}A | Vrip_pp={m.get('vrip_c',0)*1e3:5.0f}mV"
    )

out_path = os.path.join(WORK, "buck_snub_cap_out.txt")
with open(out_path, "w", encoding="utf-8") as f:
    f.write("\n".join(lines) + "\n")
print("\n".join(lines))
