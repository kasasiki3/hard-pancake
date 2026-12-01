"""セクション1 (5V降圧) と セクション3 (ロードダンプ遮断) の修正版 LTspice 実行 + 重要箇所画像クロップ + 全部品定格/LCSC監査"""
import csv
import math
import os
import re
import subprocess
from PIL import Image

ROOT = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ"
WORK = os.path.join(ROOT, "review", "r1130", "work_carbon")
LT_DIR = os.path.join(WORK, "lt_run")
LT = os.path.expandvars(r"%LOCALAPPDATA%\Programs\ADI\LTspice\LTspice.exe")

def run_lt(name, netlist):
    cir = os.path.join(LT_DIR, f"{name}.cir")
    for ext in (".log", ".raw", ".op.raw"):
        p = os.path.join(LT_DIR, f"{name}{ext}")
        if os.path.exists(p):
            os.remove(p)
    with open(cir, "w", encoding="ascii", errors="ignore") as f:
        f.write(netlist)
    subprocess.run([LT, "-b", cir], check=False, timeout=120, creationflags=0x08000000)
    log = os.path.join(LT_DIR, f"{name}.log")
    raw = open(log, "rb").read() if os.path.exists(log) else b""
    txt = raw.decode("utf-16-le" if b"\0" in raw[:40] else "utf-8", errors="ignore")
    res = {}
    for m in re.finditer(r"(?im)^\s*(\w+)\s*:.*?=\s*([-+0-9.eE]+)", txt):
        try:
            res[m.group(1).lower()] = float(m.group(2))
        except ValueError:
            pass
    if not res:
        print("WARN log tail for", name, ":", txt[-400:])
    return res

out = []
out.append("=== 1. 5V降圧 (LMR16006X 700kHz, tr/tf~5ns, 実配線ループL) 修正版 ===")
BUCK_FIX = """* LMR16006X 700kHz Buck realistic switching
Vbus vbus 0 {vin}
C13 vbus 0 {c13} Rser=8m Lser=1.2n
Lbus vbus c14p 5.0n Rser=6m Rpar=40
C14 c14p g_bk {c14} Rser=5m Lser=0.8n
Lgnd g_bk 0 0.5n Rser=1m Rpar=20
Lvin c14p vin {lloop} Rser=3m Rpar=60
Cpin vin g_bk 40p
Vramp ramp 0 PULSE(0 1 0 1418n 9n 1n 1428.6n)
Bpwm pwm_cmd 0 V=if(({d0:.4f} + 0.8*(5.015 - V(vout)) - 0.25*(I(L1)-{iload})) > V(ramp), 5, 0)
Rdrv pwm_cmd gsw 50
Cdrv gsw 0 60p
S1 vin sw gsw 0 BKSW
.model BKSW SW(Ron=0.90 Roff=1Meg Vt=2.5 Vh=-1.5)
Dbk sw vin DBODY_BK
.model DBODY_BK D(Is=1n Rs=0.4 Cjo=55p Vj=0.7 M=0.4 TT=5n)
Lsw sw sw_d3 1.2n Rser=2m Rpar=80
D3 g_bk sw_d3 D_SS16
.model D_SS16 D(Is=3u N=1.06 Rs=0.065 Cjo=140p Vj=0.45 M=0.45 TT=2n BV=65 IBV=1m)
L1 sw_d3 vout 22u Rser=0.165 Cpar=6p
C18 vout 0 11u Rser=6m Lser=1.0n
Iload vout 0 {iload}
.ic V(vout)=5.015 I(L1)={iload} V(c14p)={vin}
.options reltol=1e-3 abstol=1e-6 vntol=1e-4
.tran 0 90u 65u 0.4n
.meas TRAN vin_max MAX V(vin,g_bk)
.meas TRAN vin_min MIN V(vin,g_bk)
.meas TRAN sw_min MIN V(sw,g_bk)
.meas TRAN t_sw_m03 INTEG (if(V(sw,g_bk)<-0.3, 1e9, 0)) FROM 70u TO 71.4286u
.meas TRAN t_sw_m20 INTEG (if(V(sw,g_bk)<-2.0, 1e9, 0)) FROM 70u TO 71.4286u
.meas TRAN il1_max MAX I(L1)
.meas TRAN il1_min MIN I(L1)
.meas TRAN vout_pp PP V(vout)
.meas TRAN p_sw AVG (V(vin,sw)*I(S1))
.meas TRAN p_d3 AVG (V(g_bk,sw_d3)*I(D3))
.end
"""

for tag, vin, c13, c14, lloop, iload in [
    ("25V_nom_0A2",     25.2, "4.5u", "1.30u", "1.5n", 0.20),
    ("25V_lowC_0A6",    25.2, "3.5u", "0.50u", "1.5n", 0.60),
    ("25V_2xL_0A6",     25.2, "3.5u", "0.50u", "3.0n", 0.60),
    ("48V_clamp_0A2",   48.4, "2.0u", "0.40u", "1.5n", 0.20),
    ("48V_lowC2xL_0A6", 48.4, "2.0u", "0.25u", "3.0n", 0.60),
    ("10V_min_0A6",     10.0, "6.5u", "1.80u", "1.5n", 0.60),
]:
    d0 = min(0.90, (5.015 + 0.42 + iload*0.17) / (vin - iload*0.7 + 0.42))
    r = run_lt("fix_bk_" + tag, BUCK_FIX.format(vin=vin, c13=c13, c14=c14, lloop=lloop, iload=iload, d0=d0))
    out.append(
        f"  {tag:17s}: VIN={r.get('vin_min',0):5.2f}..{r.get('vin_max',0):5.2f}V | "
        f"SW_min={r.get('sw_min',0):6.2f}V (<-0.3V:{r.get('t_sw_m03',0):4.1f}ns, <-2V:{r.get('t_sw_m20',0):4.1f}ns) | "
        f"IL1={r.get('il1_min',0):4.2f}..{r.get('il1_max',0):4.2f}A | Vout_pp={r.get('vout_pp',0)*1e3:4.1f}mV | "
        f"P_IC={r.get('p_sw',0)*1e3:5.1f}mW, P_D3={r.get('p_d3',0)*1e3:5.1f}mW"
    )

out.append("\n=== 2. 全OFF遮断・ヒューズ溶断ロードダンプ過渡 (UIC + 実スイッチ遮断) ===")
# Turn ON low-side switch to hold motor current at IMOT0 until t=5u, then open switch so motor current dumps into VBUS!
DUMP_FIX = """* Inductive load dump when bridge goes Hi-Z at t=5us
Vbat batp 0 {vb}
Sbat batp b1 c_bat 0 SWBAT
Vcbat c_bat 0 {bctrl}
.model SWBAT SW(Ron=15m Roff=10Meg Vt=0.5)
Lwire b1 vbus 1.0u Rser=10m Rpar=200
Cbk vbus 0 {cbk} Rser=10m Lser=3n IC={vb}
Ccer vbus 0 12u Rser=2m Lser=1n IC={vb}
* SMBJ30A: Vbr=33.3V..36.9V, Vc=48.4V @ Ipp=12.4A => Rdyn = (48.4 - 35.1)/12.4 = 1.07 ohm
Btvs vbus 0 I=if(V(vbus)>{vbr}, (V(vbus)-{vbr})/1.07, 0)
* Motor: current flows from n_mot -> sh; for 0..5us, S_hold clamps sh to 0V; at t=5us S_hold opens -> sh rises to vbus+1.6V!
Vm_bemf n_mot 0 {vbemf}
Lmot n_mot sh {lmot} Rser={rmot} IC={im0}
S_hold sh 0 c_hold 0 SWHOLD
Vchold c_hold 0 PULSE(1 0 5u 50n 50n 5m 10m)
.model SWHOLD SW(Ron=2m Roff=10Meg Vt=0.5)
Dfw sh vbus D_2BODY
.model D_2BODY D(Is=2p N=2.1 Rs=4m)
.tran 0 1.5m 0 0.5u uic
.meas TRAN vbus_pk MAX V(vbus) FROM 4u TO 1.5m
.meas TRAN itvs_pk MAX I(Btvs) FROM 4u TO 1.5m
.meas TRAN ptvs_pk MAX (V(vbus)*I(Btvs)) FROM 4u TO 1.5m
.meas TRAN etvs_mj INTEG (V(vbus)*I(Btvs)*1000) FROM 4u TO 1.5m
.meas TRAN t_tvs_us INTEG (if(I(Btvs)>0.05, 1e6, 0)) FROM 4u TO 1.5m
.end
"""

for tag, vb, lmot, rmot, im0, vbemf, cbk, vbr, bctrl in [
    ("5010_50A_battON",    25.2, "40u",  "0.16",  50.0,   0.0, "300u", 33.5, "1"),
    ("5010_50A_fuseBlown", 25.2, "40u",  "0.16",  50.0,   0.0, "240u", 35.5, "0"),
    ("735_50A_100u_battON",25.2, "100u", "0.115", 50.0,   0.0, "300u", 33.5, "1"),
    ("735_50A_100u_fBlow", 25.2, "100u", "0.115", 50.0,   0.0, "240u", 35.5, "0"),
    ("735_50A_300u_fBlow", 25.2, "300u", "0.115", 50.0,   0.0, "240u", 35.5, "0"),
    ("735_75A_300u_fBlow", 25.2, "300u", "0.115", 75.0,   0.0, "240u", 35.5, "0"),
    ("Regen_28V_50A_open", 28.0, "300u", "0.115", 50.0, -15.0, "240u", 35.5, "0"),
]:
    r = run_lt("fix_dmp_" + tag, DUMP_FIX.format(
        vb=vb, lmot=lmot, rmot=rmot, im0=im0, vbemf=vbemf, cbk=cbk, vbr=vbr, bctrl=bctrl))
    out.append(
        f"  {tag:20s}: Vbus_pk={r.get('vbus_pk',0):5.2f}V | Itvs_pk={r.get('itvs_pk',0):5.2f}A | "
        f"Ptvs_pk={r.get('ptvs_pk',0):6.1f}W | Etvs={r.get('etvs_mj',0):6.2f}mJ (dur={r.get('t_tvs_us',0):5.1f}us)"
    )

with open(os.path.join(WORK, "fix_buck_dump_out.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(out) + "\n")
print("\n".join(out))

# Save visual crops of F.Cu and B.Cu
px = 15.751
im_f = Image.open(os.path.join(ROOT, "review", "r1130", "img", "F.Cu.png"))
im_b = Image.open(os.path.join(ROOT, "review", "r1130", "img", "B.Cu.png"))
im_f.crop((int(4*px), int(58*px), int(20*px), int(73*px))).save(os.path.join(WORK, "crop_q7_fcu.png"))
im_f.crop((int(24*px), int(8*px), int(42*px), int(23*px))).save(os.path.join(WORK, "crop_u6_fcu.png"))
im_b.crop((int(18*px), int(0*px), int(50*px), int(12*px))).save(os.path.join(WORK, "crop_silk_bcu.png"))
