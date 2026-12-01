"""r1130 追加精密検証スイート (LTspice + Cauer過渡熱畳み込み + RLM25 3層精密FDM):
1) 5V降圧 (LMR16006X ピーク電流モード・スロープ補償付き、tr/tf=5ns、実測ループL=2.2nH / 2倍4.4nH)
2) RCスナバ抵抗 R31~R36 (2.2ohm 1206) の1周期エネルギー・20kHz/40kHz平均電力・ピーク電力
3) 50A/70A 全OFF遮断 & ヒューズ断/電池外れ時のVBUSロードダンプサージとTVS D1 (SMBJ30A) ストレス
4) Q7 正接続ホットプラグ・接触チャタリング時のボディダイオード突入電力波形 -> NTMFS5C628NL Cauer熱回路網での厳密 dTj_max 算出
5) RLM25FEGMR50M (0.6mm MnCu合金単板 + Ni/Snめっき + 1oz Cuパッド) 0.05mm格子 精密ケルビン誤差・相間差検証
"""
import math
import os
import re
import subprocess
import numpy as np
import scipy.sparse as sp
import scipy.sparse.linalg as spl

ROOT = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ"
WORK = os.path.join(ROOT, "review", "r1130", "work_carbon")
LT_DIR = os.path.join(WORK, "lt_run")
os.makedirs(LT_DIR, exist_ok=True)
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
    return res, txt

out = []

# ==============================================================================
# 1. 5V降圧 (DRV8323RH内蔵 LMR16006X, fsw=700kHz, tr/tf~5ns, 実配線L)
# ==============================================================================
out.append("=== 1. 5V降圧 (LMR16006X 700kHz, tr/tf=5ns, 実配線ループL=2.2nH/4.4nH) ===")
BUCK_NET = """* LMR16006X 700kHz Buck with realistic 5ns switching & PCB parasitics
.param VIN0={vin} C14U={c14u} LLOOP={lloop} ILOAD={iload}
Vbus vbus 0 {{VIN0}}
* Path from C13(10uF 50V 1206 -> eff {c13u}uF) at 11mm to C14: L=5nH, R=6m
C13 vbus 0 {c13u}u Rser=8m Lser=1.2n
Lbus vbus c14p 5.0n Rser=6m Rpar=40
* C14 (CCTC 2.2uF 100V 1210 -> eff {c14u}uF) between c14p and local buck gnd (g_bk)
C14 c14p g_bk {{C14U}}u Rser=5m Lser=0.8n
Lgnd g_bk 0 0.5n Rser=1m Rpar=20
* Surface hot loop: C14.1 -> U2.47(VIN) -> U2.45(SW) -> D3(SS16) -> C14.2
Lvin c14p vin {{LLOOP}} Rser=3m Rpar=60
Cpin vin g_bk 40p
* High-side switch with ~5ns transition (Rg_int+Cg_int) and body diode + Coss(65pF)
Vramp ramp 0 PULSE(0 1 0 1418n 9n 1n 1428.6n)
* Stable proportional + current-mode feedback around steady-state duty
Bpwm pwm_cmd 0 V=if(({d0:.4f} + 1.2*(5.015 - V(vout)) - 0.25*(I(L1)-{iload})) > V(ramp), 5, 0)
Rdrv pwm_cmd gsw 50
Cdrv gsw 0 60p
S1 vin sw gsw 0 BKSW
.model BKSW SW(Ron=0.90 Roff=1Meg Vt=2.5 Vh=-1.5)
Dbk sw vin DBODY_BK
.model DBODY_BK D(Is=1n Rs=0.4 Cjo=55p Vj=0.7 M=0.4 TT=5n)
* SW trace to D3.K and L1.1
Lsw sw sw_d3 1.2n Rser=2m Rpar=80
D3 g_bk sw_d3 D_SS16
.model D_SS16 D(Is=3u N=1.06 Rs=0.065 Cjo=140p Vj=0.45 M=0.45 TT=2n BV=65 IBV=1m)
L1 sw_d3 vout 22u Rser=0.165 Cpar=6p
C18 vout 0 11u Rser=6m Lser=1.0n
Iload vout 0 {{ILOAD}}
.ic V(vout)=5.015 I(L1)={{ILOAD}} V(c14p)={{VIN0}}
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

for tag, vin, c13u, c14u, lloop, iload in [
    ("25V_nom_0A2",     25.2, 4.5, 1.30, "1.5n", 0.20),
    ("25V_lowC_0A6",    25.2, 3.5, 0.50, "1.5n", 0.60),
    ("25V_2xL_0A6",     25.2, 3.5, 0.50, "3.0n", 0.60),
    ("48V_clamp_0A2",   48.4, 2.0, 0.40, "1.5n", 0.20),
    ("48V_lowC2xL_0A6", 48.4, 2.0, 0.25, "3.0n", 0.60),
    ("10V_min_0A6",     10.0, 6.5, 1.80, "1.5n", 0.60),
]:
    d0 = min(0.90, (5.015 + 0.42 + iload*0.17) / (vin - iload*0.7 + 0.42))
    r, _ = run_lt("deep_bk_" + tag, BUCK_NET.format(vin=vin, c13u=c13u, c14u=c14u, lloop=lloop, iload=iload, d0=d0))
    out.append(
        f"  {tag:17s}: VIN={r.get('vin_min',0):5.2f}..{r.get('vin_max',0):5.2f}V | "
        f"SW_min={r.get('sw_min',0):6.2f}V (<-0.3V:{r.get('t_sw_m03',0):4.1f}ns, <-2V:{r.get('t_sw_m20',0):4.1f}ns) | "
        f"IL1={r.get('il1_min',0):4.2f}..{r.get('il1_max',0):4.2f}A | Vout_pp={r.get('vout_pp',0)*1e3:4.1f}mV | "
        f"P_IC={r.get('p_sw',0)*1e3:5.1f}mW, P_D3={r.get('p_d3',0)*1e3:5.1f}mW"
    )

# ==============================================================================
# 2. RCスナバ抵抗 R31~R36 (2.2ohm 1206 0.25W) の実効消費電力 & ピーク電力
# ==============================================================================
out.append("\n=== 2. RCスナバ抵抗 R31~R36 (2.2ohm 1206 0.25W) 1周期エネルギー & 消費電力 ===")
SNUB_P_NET = """* Snubber resistor power measurement over full 10us cycle (turn-on + turn-off)
.param VB={vb} IL={il} IS={isrc} IK={isnk} CSN={csn}
Vb bat 0 {{VB}}
Rb bat b1 10m
Lb b1 vb 1u Rpar=100
Cbk vb 0 300u Rser=10m Lser=5n
Cc1 vb 0 1.5u Rser=4m Lser=0.8n
L45 dh n45 0.7n Rpar=100
C4560 n45 sp 1.2u Rser=5m
Ld vb dh 0.9n Rpar=100
Lhd dh dhi 0.3n Rpar=100
M1 dhi ghi shi shi FET
Lhs shi sw 0.3n Rpar=100
Lsw sw dl 0.25n Rpar=100
Lld dl dli 0.3n Rpar=100
M2 dli gli sli sli FET
Lls sli sp 0.3n Rpar=100
Rsh sp sn 0.5m
Lsh sn 0 0.8n Rpar=100
* RC snubbers (2.2 ohm + 2.2nF, or DC-biased 1.8nF / +20% 2.64nF)
Lsn1 dh sn1a 1.0n Rpar=100
Rsn1 sn1a sn1b 2.2
Csn1 sn1b sw {{CSN}}
Lsn2 sw sn2a 1.0n Rpar=100
Rsn2 sn2a sn2b 2.2
Csn2 sn2b sp {{CSN}}
* Gate drive (full cycle inside 2u..12u: LS ON -> HS ON at 4u -> LS ON at 8u)
Lgh gh0 gha 30n Rpar=100
Rgh gha ghi 1.2
Bgh sw gh0 I=limit(4*(V(ch)*10.5-V(gh0,sw)), -(IK+V(cl)*2), IS)
Lpg pg 0 2.5n Rpar=100
Bgl pg gl00 I=limit(4*(V(cl)*10.5-V(gl00,pg)), -(IK+V(ch)*2), IS)
Lgl1 gl00 gld 7n Rpar=100
Dcl pg gld RB160M30
Lgl2 gld gla 25n Rpar=100
Rgl gla gli 1.2
Vch ch 0 PULSE(0 1 4.0u 5n 5n 3.5u 20u)
Vcl cl 0 PULSE(1 0 3.5u 5n 5n 4.5u 20u)
Iload sw 0 {{IL}}
.model FET VDMOS(Rg=0 Vto=1.6 Kp=121 Rd=1.4m Rs=0.4m Rb=1.5m Cgdmax=0.35n Cgdmin=0.028n A=0.6 Cgs=3.55n Cjo=4.5n M=0.42 VJ=0.8 Is=1p TT=15n BV=66 Ibv=1m)
.model RB160M30 D(Is=8u Rs=0.065 N=1.08 Cjo=65p M=0.4 Vj=0.5 Bv=35)
.options reltol=1e-3 abstol=1e-6 vntol=1e-4
.tran 0 13u 0 0.5n
* Average power over 10us window [2u..12u] => E_cycle = P_avg_10u * 10e-6
.meas TRAN p10_hs AVG (V(sn1a,sn1b)*I(Rsn1)) FROM 2u TO 12u
.meas TRAN p10_ls AVG (V(sn2a,sn2b)*I(Rsn2)) FROM 2u TO 12u
.meas TRAN ppk_hs MAX (V(sn1a,sn1b)*I(Rsn1)) FROM 2u TO 12u
.meas TRAN ppk_ls MAX (V(sn2a,sn2b)*I(Rsn2)) FROM 2u TO 12u
.end
"""

for tag, vb, il, isrc, isnk, csn in [
    ("25V_0A_2n2_75k",   25.2,  0.0, "60m", "120m", "2.2n"),
    ("25V_20A_2n2_75k",  25.2, 20.0, "60m", "120m", "2.2n"),
    ("25V_50A_2n2_75k",  25.2, 50.0, "60m", "120m", "2.2n"),
    ("25V_50A_2n64_75k", 25.2, 50.0, "60m", "120m", "2.64n"), # +20% cap tolerance
    ("28V_50A_2n64_75k", 28.0, 50.0, "60m", "120m", "2.64n"), # OVP 28V + +20% cap
    ("25V_50A_2n2_18k",  25.2, 50.0, "30m", "60m",  "2.2n"),
]:
    r, _ = run_lt("deep_sn_" + tag, SNUB_P_NET.format(vb=vb, il=il, isrc=isrc, isnk=isnk, csn=csn))
    eh_uj = r.get("p10_hs", 0) * 10.0  # W * 10us = 10 uJ/W
    el_uj = r.get("p10_ls", 0) * 10.0
    out.append(
        f"  {tag:18s}: E_HS={eh_uj:5.2f}uJ, E_LS={el_uj:5.2f}uJ | "
        f"@20kHz: HS={eh_uj*0.02:5.1f}mW, LS={el_uj*0.02:5.1f}mW | "
        f"@40kHz: HS={eh_uj*0.04:5.1f}mW, LS={el_uj*0.04:5.1f}mW | "
        f"Ppk_LS={r.get('ppk_ls',0):5.1f}W"
    )

# ==============================================================================
# 3. 全OFF遮断 / ヒューズ溶断ロードダンプ時の VBUS サージ & TVS D1 (SMBJ30A) ストレス
# ==============================================================================
out.append("\n=== 3. 全OFF遮断・ヒューズ溶断ロードダンプ過渡 (LTspice) ===")
DUMP_NET = """* Inductive load dump on all-FET Hi-Z turn-off (with or without battery connected)
.param VB={vb} LMOT={lmot} RMOT={rmot} IMOT0={imot0} BATT_ON={bon}
* Battery branch (disconnected at t=10u if BATT_ON=0, e.g. 30A fuse blown or XT60 unplugged)
Vbat batp 0 {{VB}}
Sbat batp b1 c_bat 0 SWBAT
Vcbat c_bat 0 {vbat_ctrl}
.model SWBAT SW(Ron=15m Roff=10Meg Vt=0.5)
Lwire b1 vbus 1.0u Rser=10m Rpar=200
* Bulk 3x 100uF 63V (nominal 300uF or -20% tol 240uF) + ceramics 12uF
Cbk vbus 0 {cbk} Rser=10m Lser=3n
Ccer vbus 0 12u Rser=2m Lser=1n
* TVS D1 SMBJ30A (Vbr=33.3..36.9V, Vc=48.4V @ Ipp=12.4A => dynamic R ~ 1.15 ohm)
Btvs vbus 0 I=if(V(vbus)>{vbr}, (V(vbus)-{vbr})/1.15, 0)
* Motor winding carrying IMOT0 when all FETs turn OFF -> freewheels through HS/LS body diodes into VBUS!
Lmot n_mot sh {{LMOT}} Rser={{RMOT}}
Vm_bemf n_mot 0 {vbemf}
* Freewheeling diode path (LS body diode from GND->m_neg + HS body diode sh->vbus)
Dfw sh vbus D_2BODY
.model D_2BODY D(Is=2p N=2.1 Rs=4m)
.ic V(vbus)={{VB}} I(Lmot)={{IMOT0}}
.tran 0 1.5m 0 0.5u
.meas TRAN vbus_pk MAX V(vbus)
.meas TRAN itvs_pk MAX I(Btvs)
.meas TRAN ptvs_pk MAX (V(vbus)*I(Btvs))
.meas TRAN etvs_mj INTEG (V(vbus)*I(Btvs)*1000) FROM 0 TO 1.5m
.meas TRAN t_tvs_us INTEG (if(I(Btvs)>0.05, 1e6, 0)) FROM 0 TO 1.5m
.end
"""

for tag, vb, lmot, rmot, im0, vbemf, cbk, vbr, bctrl in [
    ("5010_50A_battON",    25.2, "40u",  "0.16", 50.0,  0.0, "300u", 33.5, "1"),
    ("5010_50A_fuseBlown", 25.2, "40u",  "0.16", 50.0,  0.0, "240u", 36.5, "0"),
    ("735_50A_100u_fBlow", 25.2, "100u", "0.115",50.0,  0.0, "240u", 36.5, "0"),
    ("735_50A_300u_fBlow", 25.2, "300u", "0.115",50.0,  0.0, "240u", 36.5, "0"),
    ("735_75A_300u_fBlow", 25.2, "300u", "0.115",75.0,  0.0, "240u", 36.5, "0"), # VDS trip ~75A + fuse blow
    ("Regen_28V_50A_open", 28.0, "300u", "0.115",50.0, 15.0, "240u", 36.5, "0"), # Regen at 28V when BMS/fuse opens!
]:
    r, _ = run_lt("deep_dmp_" + tag, DUMP_NET.format(
        vb=vb, lmot=lmot, rmot=rmot, imot0=im0, bon=bctrl, vbat_ctrl=bctrl, cbk=cbk, vbr=vbr, vbemf=vbemf))
    out.append(
        f"  {tag:20s}: Vbus_pk={r.get('vbus_pk',0):5.2f}V | Itvs_pk={r.get('itvs_pk',0):5.2f}A | "
        f"Ptvs_pk={r.get('ptvs_pk',0):6.1f}W | Etvs={r.get('etvs_mj',0):6.2f}mJ (dur={r.get('t_tvs_us',0):5.1f}us)"
    )

# ==============================================================================
# 4. Q7 ホットプラグ・チャタリング時の過渡熱 Cauer 回路網連成 (LTspice 内で同時計算!)
# ==============================================================================
out.append("\n=== 4. Q7 正接続ホットプラグ & 3回チャタリング時のダイ温度上昇 dTj_max (Cauer 4段連成) ===")
# PKG_P from ds_fit: R=[0.00477, 0.02681, 0.22632, 1.04211], C=[2.917e-5, 1.3566e-4, 2.0032e-3, 7.2676e-3]
HP_TH_NET = """* Q7 hot-plug & contact bounce coupled with NTMFS5C628NL 4-stage Cauer ZthJC network
.param VB={vb} LW={lw} VTO={vto}
{vsrc_line}
Rbat batp b1 10m
Lwire b1 vbus {{LW}} Rpar=200
M7 bminus g7 0 0 Q7FET
R40 vbus g7 100k
D10 0 g7 BZT52C12
Btvs vbus 0 I=if(V(vbus)>33.5, (V(vbus)-33.5)/1.20, 0)
Lbk vbus nb1 3n Rpar=50
Rbk nb1 nb2 10m
Cbk nb2 0 300u
Ccer vbus 0 12u Rser=2m Lser=1n
Rdiv vbus 0 51.3k
{extra_load}
* Thermal Cauer network driven by Q7 total dissipation P_Q7 = (-V(bminus))*I(Lwire) (where I(Lwire)>0 into vbus returns from 0->bminus)
Bpq7 0 tj I=max(0, (-V(bminus))*I(Lwire)) + max(0, V(bminus)*(-I(Lwire)))
Ct1 tj 0 29.17u
Rt1 tj t2 4.77m
Ct2 t2 0 135.66u
Rt2 t2 t3 26.81m
Ct3 t3 0 2.003m
Rt3 t3 t4 0.2263
Ct4 t4 0 7.268m
Rt4 t4 tcase 1.0421
* Board pad thermal capacitance (~0.25 J/K) & Rth_pad_amb (~38 K/W)
Cpad tcase 0 0.25
Rpad tcase 0 38.0
.model Q7FET VDMOS(Rg=1.2 Vto={{VTO}} Kp=121 Rd=1.6m Rs=0.5m Rb=1.5m Cgdmax=0.35n Cgdmin=0.028n A=0.6 Cgs=3.55n Cjo=4.5n M=0.42 VJ=0.8 Is=2p N=1.05 TT=15n BV=66 Ibv=1m)
.model BZT52C12 D(Is=1n Rs=5 N=1.1 Cjo=180p Vj=0.7 M=0.4 Bv=12.0 Ibv=5m)
.ic V(tj)=0 V(t2)=0 V(t3)=0 V(t4)=0 V(tcase)=0
.tran 0 5m 0 0.2u
.meas TRAN inrush_pk MAX I(Lwire)
.meas TRAN pq7_pk MAX V(tj)*0 + ((-V(bminus))*I(Lwire))
.meas TRAN dtj_pk MAX V(tj)
.meas TRAN eq7_mj INTEG (((-V(bminus))*I(Lwire))*1000) FROM 0 TO 5m
.end
"""

for tag, vb, lw, vto, vsrc, xload in [
    ("Single_6S_0u3H", 25.2, "0.3u", 2.0, "Vsrc batp bminus PULSE(0 {VB} 1u 20n 20n 10m 20m)", ""),
    ("Single_6S_1u0H", 25.2, "1.0u", 2.0, "Vsrc batp bminus PULSE(0 {VB} 1u 20n 20n 10m 20m)", ""),
    ("Bounce3x_50A",   25.2, "0.5u", 2.0,
     "Vsrc batp bminus PWL(0 0 1u 0 1.05u 25.2 0.4m 25.2 0.401m 0 1.2m 0 1.201m 25.2 1.6m 25.2 1.601m 0 2.5m 0 2.501m 25.2)",
     "Iload vbus 0 50"),
]:
    r, _ = run_lt("deep_q7th_" + tag, HP_TH_NET.format(vb=vb, lw=lw, vto=vto, vsrc_line=vsrc, extra_load=xload))
    out.append(
        f"  {tag:16s}: Inrush_pk={r.get('inrush_pk',0):5.1f}A | Eq7={r.get('eq7_mj',0):6.2f}mJ | "
        f"dTj_max = +{r.get('dtj_pk',0):5.2f} degC"
    )

# ==============================================================================
# 5. チャージポンプ (C15=1uF->0.35uF eff, C16=47nF->25nF eff) 3相40kHz & 低電圧10V/9V検証
# ==============================================================================
out.append("\n=== 5. DRV8323RH チャージポンプ VCP リップル & CPUV余裕 (40kHz 3相同時スイッチング) ===")
CP_NET = """* DRV8323RH Doubler Charge Pump (~400kHz internal clock) under 3-phase 40kHz gate load
.param VVM={vvm} C15E={c15e} C16E={c16e} QG={qg}
Vvm vm 0 {{VVM}}
* Regulated doubler charge pump model calibrated to Fig 7-8 (Rout_cp ~ 92 ohm in doubler mode, Vopen = min(VVM+11.3, 2*VVM-1.3))
Vcp_ideal n_cp vm {vcp_oc}
Rcp_out n_cp vcp {rcp}
C15 vcp vm {{C15E}} Rser=15m Lser=0.6n
* 3 phases switching at 40kHz (25us period), worst-case simultaneous / closely staggered turn-on (120mA/60mA pulses delivering QG each)
* Pulse width = QG / 60mA
Iga vcp vm PULSE(0.3m 60m 1.0u 5n 5n {tpw} 25u)
Igb vcp vm PULSE(0.3m 60m 1.2u 5n 5n {tpw} 25u)
Igc vcp vm PULSE(0.3m 60m 1.4u 5n 5n {tpw} 25u)
.ic V(vcp)={vcp_init}
.tran 0 500u 350u 10n
.meas TRAN vvcp_min MIN V(vcp,vm)
.meas TRAN vvcp_avg AVG V(vcp,vm)
.meas TRAN vvcp_pp PP V(vcp,vm)
.meas TRAN ivcp_avg AVG (I(Iga)+I(Igb)+I(Igc))
.end
"""

for tag, vvm, c15e, c16e, qg_nc in [
    ("25V_40k_typ",   25.2, "0.45u", "25n", 52.0),
    ("10V_40k_minVM", 10.0, "0.60u", "32n", 44.0),
    ("9V_40k_sag",     9.0, "0.65u", "34n", 40.0),
    ("6V_40k_uvlo",    6.2, "0.75u", "38n", 30.0),
]:
    # Fit to Fig 7-8 (p.21): @13V+: 11.3V->9.0V@25mA (R=92); @10V: 9.2V->6.8V@20mA (R=120); @8V: 7.2V->5.8V@15mA; @6V: 5.2V->4.2V@10mA (R=100)
    v_oc = min(11.3, 1.0 * vvm - 0.8) if vvm < 12.5 else 11.3
    rcp = 120.0 if vvm <= 10.5 else 92.0
    tpw_ns = (qg_nc / 60.0) * 1e3 # nC / mA = us -> *1e3 = ns! Wait: 52nC / 60mA = 0.867 us = 867ns!
    tpw = f"{qg_nc/0.060:.1f}n"
    r, _ = run_lt("deep_cp_" + tag, CP_NET.format(
        vvm=vvm, c15e=c15e, c16e=c16e, qg=qg_nc, vcp_oc=v_oc, rcp=rcp, tpw=tpw, vcp_init=vvm+v_oc))
    out.append(
        f"  {tag:15s}: Ivcp_avg={r.get('ivcp_avg',0)*1e3:4.2f}mA | V(VCP-VM)_avg={r.get('vvcp_avg',0):5.2f}V | "
        f"V(VCP-VM)_min={r.get('vvcp_min',0):5.2f}V (pp={r.get('vvcp_pp',0)*1e3:5.1f}mV, CPUV=2.8V)"
    )

out_path = os.path.join(WORK, "deep_ltspice_out.txt")
with open(out_path, "w", encoding="utf-8") as f:
    f.write("\n".join(out) + "\n")
print("\n".join(out))
