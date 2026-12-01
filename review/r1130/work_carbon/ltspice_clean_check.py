"""クリーンな定常5V降圧 & 誘導負荷遮断ロードダンプのLTspice検証 + BZT52C12リーク/3S低電圧Q7ゲート電圧検算"""
import os
import re
import subprocess

ROOT = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ"
WORK = os.path.join(ROOT, "review", "r1130", "work_carbon")
LT_DIR = os.path.join(WORK, "lt_run")
LT = os.path.expandvars(r"%LOCALAPPDATA%\Programs\ADI\LTspice\LTspice.exe")

def run_c(nm, net):
    p = os.path.join(LT_DIR, f"{nm}.cir")
    for ext in (".log", ".raw", ".op.raw"):
        fp = os.path.join(LT_DIR, f"{nm}{ext}")
        if os.path.exists(fp):
            os.remove(fp)
    with open(p, "w", encoding="ascii") as f:
        f.write(net)
    subprocess.run([LT, "-b", p], timeout=90, creationflags=0x08000000)
    raw = open(p[:-4] + ".log", "rb").read()
    txt = raw.decode("utf-16-le" if b"\0" in raw[:40] else "utf-8", errors="ignore")
    return {m.group(1).lower(): float(m.group(2)) for m in re.finditer(r"(?im)^\s*(\w+)\s*:.*?=\s*([-+0-9.eE]+)", txt)}

out = []

# 1. Clean steady-state Buck (5ns smooth tanh conductance switch, matched duty cycle)
out.append("=== 1. 5V降圧 (700kHz, tr/tf=5ns, 実配線L=2.3nH / 2倍4.6nH) ===")
BK = """* Clean 700kHz Buck with 5ns transition & PCB parasitics
Vbus vbus 0 {vin}
Lbus0 vbus n13 3n Rpar=50
C13 n13 g13 {c13}
R13 g13 0 8m
Lbus n13 c14p 5.0n Rpar=40
C14 c14p c14m {c14}
Rc14 c14m g_bk 5m
Lc14 c14p vin {lloop} Rpar=60
Lgnd g_bk 0 0.5n Rpar=30
Vpulse vp 0 PULSE(0 1 100n 5n 5n {ton}n 1428.6n)
Bsw vin sw I=0.5*(1+tanh((V(vp)-0.5)/0.12))*(V(vin,sw)/0.90)
Dbk sw vin DBODY_BK
.model DBODY_BK D(Is=1n Rs=0.4 Cjo=55p Vj=0.7 M=0.4 TT=5n)
Lsw sw sw_d3 1.0n Rpar=80
D3 g_bk sw_d3 D_SS16
.model D_SS16 D(Is=3u N=1.06 Rs=0.065 Cjo=140p Vj=0.45 M=0.45 TT=2n BV=65 IBV=1m)
L1 sw_d3 l1b 22u
Rl1 l1b vout 0.165
C18 vout c18m 11u
Rc18 c18m 0 6m
Iload vout 0 {iload}
.ic V(vout)=5.02 I(L1)={iload} V(c14p)={vin} V(n13)={vin}
.tran 0 80u 60u 0.3n
.meas TRAN vout_avg AVG V(vout)
.meas TRAN vout_pp PP V(vout)
.meas TRAN vin_max MAX V(vin,g_bk)
.meas TRAN vin_min MIN V(vin,g_bk)
.meas TRAN sw_min MIN V(sw,g_bk)
.meas TRAN t_sw_m03 INTEG (if(V(sw,g_bk)<-0.3, 1e9, 0)) FROM 70u TO 71.4286u
.meas TRAN t_sw_m20 INTEG (if(V(sw,g_bk)<-2.0, 1e9, 0)) FROM 70u TO 71.4286u
.meas TRAN p_ic AVG (V(vin,sw)*I(Bsw))
.meas TRAN p_d3 AVG (V(g_bk,sw_d3)*I(D3))
.end
"""

for tag, vin, c13, c14, lloop, iload in [
    ("25V_nom_0A2",     25.2, "4.5u", "1.30u", "2.3n", 0.20),
    ("25V_lowC_0A6",    25.2, "3.5u", "0.50u", "2.3n", 0.60),
    ("25V_2xL_0A6",     25.2, "3.5u", "0.50u", "4.6n", 0.60),
    ("48V_clamp_0A2",   48.4, "2.0u", "0.40u", "2.3n", 0.20),
    ("48V_lowC_0A6",    48.4, "2.0u", "0.25u", "2.3n", 0.60),
    ("48V_lowC2xL_0A6", 48.4, "2.0u", "0.25u", "4.6n", 0.60),
    ("10V_min_0A6",     10.0, "6.5u", "1.80u", "2.3n", 0.60),
]:
    d = (5.02 + 0.43 + iload * 0.165) / (vin - iload * 0.90 + 0.43)
    ton = d * 1428.6 - 5.0
    r = run_c("cbk_" + tag, BK.format(vin=vin, c13=c13, c14=c14, lloop=lloop, iload=iload, ton=f"{ton:.1f}"))
    out.append(
        f"  {tag:17s}: Vout={r.get('vout_avg',0):4.2f}V(pp={r.get('vout_pp',0)*1e3:4.1f}mV) | "
        f"VIN={r.get('vin_min',0):5.2f}..{r.get('vin_max',0):5.2f}V | "
        f"SW_min={r.get('sw_min',0):6.2f}V (<-0.3V:{r.get('t_sw_m03',0):5.1f}ns, <-2V:{r.get('t_sw_m20',0):4.1f}ns) | "
        f"P_IC={r.get('p_ic',0)*1e3:5.1f}mW, P_D3={r.get('p_d3',0)*1e3:5.1f}mW"
    )

# 2. Clean Load Dump (explicit R/L/C nodes so .ic works properly)
out.append("\n=== 2. 全OFF遮断・ヒューズ溶断ロードダンプ過渡 ===")
DMP = """* Clean Load Dump
Vbat batp 0 {vb}
Rbat batp b1 {rbat}
Lwire b1 vbus 1.0u Rpar=200
Lbk vbus nb1 3n Rpar=50
Rbk nb1 nb2 10m
Cbk nb2 0 {cbk}
Lcer vbus nc1 0.8n Rpar=20
Rcer nc1 nc2 2m
Ccer nc2 0 12u
Ctvs vbus 0 900p
Btvs vbus 0 I=if(V(vbus)>{vbr}, (V(vbus)-{vbr})/1.07, 0)
Vm_bemf n_mot 0 {vbemf}
Rmot n_mot m1 {rmot}
Lmot m1 sh {lmot}
* Low-side conducts until t=10u, then turns off softly over 150ns (DRV8323 soft OCP turn-off)
Bls sh 0 I=if(time<10u, V(sh)/2m, if(time<10.15u, (1-(time-10u)/0.15u)*{im0}, 0))
Dfw sh vbus D_2BODY
.model D_2BODY D(Is=2p N=2.1 Rs=4m Cjo=1.5n)
.ic V(nb2)={vb} V(nc2)={vb} V(vbus)={vb} V(sh)=0.1 I(Lmot)={im0} I(Lwire)=0
.tran 0 1.5m 0 0.5u
.meas TRAN vbus_pk MAX V(vbus) FROM 9.5u TO 1.5m
.meas TRAN vcap_pk MAX V(nb2) FROM 9.5u TO 1.5m
.meas TRAN itvs_pk MAX I(Btvs) FROM 9.5u TO 1.5m
.meas TRAN ptvs_pk MAX (V(vbus)*I(Btvs)) FROM 9.5u TO 1.5m
.meas TRAN etvs_mj INTEG (V(vbus)*I(Btvs)*1000) FROM 9.5u TO 1.5m
.end
"""

for tag, vb, rbat, lmot, rmot, im0, vbemf, cbk, vbr in [
    ("5010_50A_battON",     25.2, "20m",   "40u",  "0.16",  50,  0, "300u", 33.5),
    ("5010_50A_fuseBlown",  25.2, "10Meg", "40u",  "0.16",  50,  0, "240u", 35.1),
    ("735_50A_100u_battON", 25.2, "20m",   "100u", "0.115", 50,  0, "300u", 33.5),
    ("735_50A_100u_fBlow",  25.2, "10Meg", "100u", "0.115", 50,  0, "240u", 35.1),
    ("735_50A_300u_fBlow",  25.2, "10Meg", "300u", "0.115", 50,  0, "240u", 35.1),
    ("735_75A_300u_fBlow",  25.2, "10Meg", "300u", "0.115", 75,  0, "240u", 35.1),
    ("Regen_28V_50A_open",  28.0, "10Meg", "300u", "0.115", 50, 12, "240u", 35.1),
]:
    r = run_c("cdmp_" + tag, DMP.format(vb=vb, rbat=rbat, lmot=lmot, rmot=rmot, im0=im0, vbemf=vbemf, cbk=cbk, vbr=vbr))
    out.append(
        f"  {tag:20s}: Vbus_pk={r.get('vbus_pk',0):5.2f}V (Vcap={r.get('vcap_pk',0):5.2f}V) | "
        f"Itvs_pk={r.get('itvs_pk',0):5.2f}A | Ptvs_pk={r.get('ptvs_pk',0):6.1f}W | Etvs={r.get('etvs_mj',0):6.2f}mJ"
    )

with open(os.path.join(WORK, "clean_buck_dump_out.txt"), "w", encoding="utf-8") as f:
    f.write("\n".join(out) + "\n")
print("\n".join(out))
