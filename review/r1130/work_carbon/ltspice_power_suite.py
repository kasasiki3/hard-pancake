"""r1130 パワー段・逆接保護・短絡・回生のLTspice総合検証スイート。
出力ファイル・ログはすべて review/r1130/work_carbon/lt_run/ 内に生成する。"""
import math
import os
import re
import subprocess
import sys

LT = os.path.expandvars(r"%LOCALAPPDATA%\Programs\ADI\LTspice\LTspice.exe")
OUT = os.path.join(os.path.dirname(os.path.abspath(__file__)), "lt_run")
os.makedirs(OUT, exist_ok=True)

def run_lt(name, netlist):
    cir = os.path.join(OUT, name + ".cir")
    with open(cir, "w", encoding="ascii") as f:
        f.write(netlist)
    subprocess.run([LT, "-b", cir], timeout=180, creationflags=0x08000000)
    log_path = cir[:-4] + ".log"
    raw = open(log_path, "rb").read()
    txt = raw.decode("utf-16-le" if b"\0" in raw[:40] else "utf-8", errors="ignore")
    res = {}
    for m in re.finditer(r"(?im)^(\w+):.*?=\s*([-+0-9.eE]+)", txt):
        res[m.group(1).lower()] = float(m.group(2))
    if not res:
        print(f"  [WARN] {name} no meas parsed. Tail:\n" + txt[-500:])
    return res

# ==============================================================================
# TEST 1: ハーフブリッジ・スイッチング過渡（r1130実定数: スナバ2.2R+2.2nF, C45+C60並列, RB160M-30 T字実配線, Vto温度依存）
# ==============================================================================
HB_TMPL = """* r1130 half-bridge switching with actual T-split GL clamp & 2.2R+2.2nF snubber
.param VB={vb} IL={il} IS={isrc} IK={isnk} VTO={vto} KP={kp} RDS_F={rds_f}
.param LCAP={lcap} LD={ld} LSW={lsw} LSH={lsh} LRET={lret} LPG={lpg}
.param LGH={lgh} LGL1={lgl1} LGL2={lgl2} LCL={lcl} L45={l45} C22U={c22u}
Vb bat 0 {{VB}}
Rb bat b1 10m
Lb b1 vb 1u Rpar=100
Lbk vb k1 8n Rpar=100
Rbk k1 k2 30m
Cbk k2 0 100u
Lk2 vb k3 10n Rpar=100
Rk2 k3 k4 15m
Ck2 k4 0 200u
* Phase ceramic: 2.2uF 100V (CCTC C5449052, DC bias varied) + 0.1uF 100V
Lc1 vb c1 {{LCAP}} Rpar=100
Rc1 c1 c2 4m
Cc1 c2 gl0 {{C22U}}
Lc2 vb c3 0.5n Rpar=100
Rc3 c3 c4 15m
Cc2 c4 gl0 0.09u
Lret gl0 0 {{LRET}} Rpar=100
* High-frequency loop cap C45 + C60 (2x 1uF 100V 0805 -> ~1.2uF at 25V) from dh to sp
L45 dh n45 {{L45}} Rpar=100
R45 n45 n45b 5m
C4560 n45b sp 1.2u
* Main bridge
Ld vb dh {{LD}} Rpar=100
Lhd dh dhi 0.3n Rpar=100
M1 dhi ghi shi shi FET
Lhs shi sw 0.3n Rpar=100
Lsw sw dl {{LSW}} Rpar=100
Lld dl dli 0.3n Rpar=100
M2 dli gli sli sli FET
Lls sli sp 0.3n Rpar=100
Rsh sp sn 0.5m
Lsh sn 0 {{LSH}} Rpar=100
* RC snubbers (2.2 ohm 1206 + 2.2nF 100V 0603, Lsnub ~ 1.2nH)
Lsn1 dh sn1a 1.2n Rpar=100
Rsn1 sn1a sn1b 2.2
Csn1 sn1b sw 2.0n
Lsn2 sw sn2a 1.2n Rpar=100
Rsn2 sn2a sn2b 2.2
Csn2 sn2b sp 2.0n
* High-side gate
Lgh gh0 gha {{LGH}} Rpar=100
Rgh gha ghi 1.2
Bgh sw gh0 I=limit(4*(V(ch)*10.5-V(gh0,sw)), -(IK+V(cl)*2), IS)
* Low-side gate with actual U2 -> D7/8/9 -> Q_LS split and RB160M-30 to PGND/GND
Lpg pg 0 {{LPG}} Rpar=100
Bgl pg gl00 I=limit(4*(V(cl)*10.5-V(gl00,pg)), -(IK+V(ch)*2), IS)
Lgl1 gl00 gld {{LGL1}} Rpar=100
{dclamp_line}
Lgl2 gld gla {{LGL2}} Rpar=100
Rgl gla gli 1.2
Vch ch 0 PULSE(0 1 3u 5n 5n 4u 100u)
Vcl cl 0 PULSE(1 0 1.5u 5n 5n 7.5u 100u)
Iload {ldir}
Cp sw 0 100p
.model FET VDMOS(Rg=0 Vto={{VTO}} Kp={{KP}} Rd={{1.4m*RDS_F}} Rs={{0.4m*RDS_F}} Rb=1.5m Cgdmax=0.35n Cgdmin=0.028n A=0.6 Cgs=3.55n Cjo=4.5n M=0.42 VJ=0.8 Is=1p TT={tt} BV=66 Ibv=1m Rds=10Meg)
.model RB160M30 D(Is=8u Rs=0.065 N=1.08 Cjo=65p M=0.4 Vj=0.5 Bv=35)
.options reltol=1e-3 abstol=1e-6 vntol=1e-4 cshunt=1e-15
.tran 0 12u 0 0.5n
.meas TRAN vdsl_pk MAX V(dli,sli) FROM 1u TO 12u
.meas TRAN vdsh_pk MAX V(dhi,shi) FROM 1u TO 12u
.meas TRAN sw_min MIN V(sw) FROM 1u TO 12u
.meas TRAN sw_max MAX V(sw) FROM 1u TO 12u
.meas TRAN sp_min MIN V(sp) FROM 1u TO 12u
.meas TRAN sp_max MAX V(sp) FROM 1u TO 12u
.meas TRAN glpin_min MIN V(gl00,pg) FROM 1u TO 12u
.meas TRAN glfet_bump MAX V(gli,sli) FROM 2.8u TO 6.5u
.meas TRAN ghfet_bump MAX V(ghi,shi) FROM 8.8u TO 11.5u
.meas TRAN idl_shoot MAX I(Lld) FROM 2.9u TO 4.5u
.meas TRAN idh_pk MAX I(Lhd) FROM 2.9u TO 4.5u
.meas TRAN vb_pk MAX V(vb) FROM 1u TO 12u
.meas TRAN vb_min MIN V(vb) FROM 1u TO 12u
.end
"""

print("=== TEST 1: ハーフブリッジ過渡（実配線T字GLクランプ・2.2R+2.2nF・温度Vto・DCバイアス感度） ===")
PHASES = {
    # 1x (0.75 nH/mm approx) and 2x
    "A_1x": dict(ld="0.9n", lsw="0.25n", lsh="0.8n", lret="0.5n", lcap="0.4n", l45="0.7n", lpg="2.5n", lgh="35n", lgl1="7.2n", lgl2="25n", lcl="1.2n"),
    "B_1x": dict(ld="0.9n", lsw="0.25n", lsh="0.8n", lret="0.5n", lcap="0.4n", l45="0.7n", lpg="2.0n", lgh="25n", lgl1="2.2n", lgl2="26n", lcl="1.0n"),
    "A_2x": dict(ld="1.8n", lsw="0.50n", lsh="1.6n", lret="1.0n", lcap="0.8n", l45="1.4n", lpg="4.0n", lgh="50n", lgl1="12n",  lgl2="38n", lcl="2.0n"),
}

cases_t1 = [
    ("A_1x_25C_typ", "A_1x", 50, 25.2, "60m", "120m", 1.6, 121, 1.0, "1.2u", "15n", True, 1),
    ("A_1x_25C_in",  "A_1x", 50, 25.2, "60m", "120m", 1.6, 121, 1.0, "1.2u", "15n", True, -1),
    ("B_1x_25C_typ", "B_1x", 50, 25.2, "60m", "120m", 1.6, 121, 1.0, "1.2u", "15n", True, 1),
    ("A_2x_25C_typ", "A_2x", 50, 25.2, "60m", "120m", 1.6, 121, 1.0, "1.2u", "15n", True, 1),
    ("A_2x_25C_in",  "A_2x", 50, 25.2, "60m", "120m", 1.6, 121, 1.0, "1.2u", "15n", True, -1),
    # Vto min at 25C (1.2V) and at 125C (0.70V) and 150C (0.58V)!
    ("A_1x_25C_vt12", "A_1x", 50, 25.2, "60m", "120m", 1.2, 121, 1.0, "1.2u", "15n", True, 1),
    ("A_1x_125C_vt07","A_1x", 50, 25.2, "60m", "120m", 0.70, 90, 1.55,"1.2u", "22n", True, 1),
    ("A_2x_125C_vt07","A_2x", 50, 25.2, "60m", "120m", 0.70, 90, 1.55,"1.2u", "22n", True, 1),
    ("A_2x_125C_nocl","A_2x", 50, 25.2, "60m", "120m", 0.70, 90, 1.55,"1.2u", "22n", False, 1),
    # CCTC 2.2uF severe DC bias degradation (0.4uF effective instead of 1.2uF)
    ("A_2x_lowC22u",  "A_2x", 50, 25.2, "60m", "120m", 1.2, 121, 1.0, "0.4u", "15n", True, 1),
    # 70A peak (CSA full scale / near VDS trip) + 28V regen bus
    ("A_2x_70A_28V",  "A_2x", 70, 28.0, "60m", "120m", 0.70, 90, 1.55,"0.8u", "22n", True, 1),
]

for tag, phk, il, vb, isrc, isnk, vto, kp, rf, c22u, tt, use_cl, sgn in cases_t1:
    p = dict(PHASES[phk])
    dcl = "Lcl pg dcla {LCL} Rpar=50\nDcl dcla gld RB160M30" if use_cl else "* no D7"
    ldir = "sw 0 {IL}" if sgn > 0 else "0 sw {IL}"
    net = HB_TMPL.format(vb=vb, il=il, isrc=isrc, isnk=isnk, vto=vto, kp=kp, rds_f=rf,
                         c22u=c22u, tt=tt, dclamp_line=dcl, ldir=ldir, **p)
    r = run_lt("hb_" + tag, net)
    print(f"  {tag:17s}: Vdsl={r.get('vdsl_pk',0):5.1f}V Vdsh={r.get('vdsh_pk',0):5.1f}V SWmin={r.get('sw_min',0):5.2f}V "
          f"SPmin={r.get('sp_min',0):5.2f}V GLpin={r.get('glpin_min',0):5.2f}V GLbump={r.get('glfet_bump',0):4.2f}V "
          f"Ishoot_LS={r.get('idl_shoot',0):5.1f}A Ipk_HS={r.get('idh_pk',0):5.1f}A")

# ==============================================================================
# TEST 2: 逆接保護 Q7 + R40(100k) + D10(BZT52C12) 過渡＆定常検証
# ==============================================================================
print("\n=== TEST 2A: 正接続ホットプラグ突入電流・VBUSオーバーシュート・Q7過渡熱エネルギー ===")
HP_TMPL = """* Hot-plug positive connection (XT60 live insertion)
.param VB={vb} RBAT={rbat} LW={lw} VTO={vto}
* Switch closes at t=1u with 20ns transition
Vsrc batp bminus PULSE(0 {{VB}} 1u 20n 20n 50m 100m)
Rbat batp b1 {{RBAT}}
Lwire b1 vbus {{LW}} Rpar=200
* Q7 between bminus (Drain) and 0=GND (Source)
M7 bminus g7 0 0 Q7FET
R40 vbus g7 100k
D10 0 g7 BZT52C12
* Input TVS D1 SMBJ30A (33.3V breakdown -> 48.4V @ 12.4A -> Rs=1.22 ohm)
D1 0 vbus SMBJ30A
* Bulk caps 3x 100uF 63V (ESR=30m/3=10m, ESL~3n) + ceramics (~12uF effective, ESR=2m)
Lbk vbus nb1 3n Rpar=50
Rbk nb1 nb2 {esr_bulk}
Cbk nb2 0 {c_bulk}
Lcer vbus nc1 1n Rpar=20
Rcer nc1 nc2 2m
Ccer nc2 0 12u
* Load resistor / active load
Rdiv vbus 0 50k
{extra_load}
.model Q7FET VDMOS(Rg=1.2 Vto={{VTO}} Kp=121 Rd=1.4m Rs=0.4m Rb=1.5m Cgdmax=0.35n Cgdmin=0.028n A=0.6 Cgs=3.55n Cjo=4.5n M=0.42 VJ=0.8 Is=2p N=1.05 TT=15n BV=66 Ibv=1m)
.model BZT52C12 D(Is=1n Rs=5 N=1.1 Cjo=180p Vj=0.7 M=0.4 Bv=12.0 Ibv=5m)
.model SMBJ30A D(Is=10n Rs=0.08 N=1.1 Cjo=900p Bv=33.5 Ibv=1m)
* Add series resistance for breakdown slope of SMBJ30A: Bv=33.5 + Rs_bv*I -> use behavioral TVS in parallel for exact clamping!
Btvs vbus 0 I=if(V(vbus)>33.5, (V(vbus)-33.5)/1.20, 0)
.options reltol=1e-3 abstol=1e-6 vntol=1e-4
.tran 0 3m 0 0.2u
.meas TRAN vbus_pk MAX V(vbus)
.meas TRAN inrush_pk MAX I(Lwire)
.meas TRAN vds7_min MIN V(bminus)
.meas TRAN pq7_pk MAX V(0,bminus)*(-I(Lwire))
.meas TRAN eq7_mj INTEG (V(0,bminus)*(-I(Lwire))*1000) FROM 0 TO 3m
.meas TRAN itvs_pk MAX I(Btvs)
.meas TRAN etvs_mj INTEG (V(vbus)*I(Btvs)*1000) FROM 0 TO 3m
.meas TRAN t_vgs45 WHEN V(g7)=4.5 RISE=1
.meas TRAN t_vgs80 WHEN V(g7)=8.0 RISE=1
.end
"""

hp_cases = [
    ("6S_lowZ_0u3H",  25.2, "10m", "0.3u", 1.6, "10m", "300u", ""),
    ("6S_lowZ_1uH",   25.2, "10m", "1.0u", 1.6, "10m", "300u", ""),
    ("6S_lowZ_3uH",   25.2, "15m", "3.0u", 1.6, "10m", "300u", ""),
    ("6S_cold_ESR2x", 25.2, "10m", "1.0u", 2.0, "20m", "240u", ""),
    ("3S_10V_1uH",    10.0, "15m", "1.0u", 2.0, "10m", "300u", ""),
    # Contact bounce / brownout recovery under 30A load!
    ("6S_30Aload_1uH",25.2, "12m", "1.0u", 2.0, "10m", "300u", "Iload vbus 0 PULSE(0 30 2u 1u 1u 3m 10m)"),
]

for tag, vb, rbat, lw, vto, esr, cb, xload in hp_cases:
    r = run_lt("hp_" + tag, HP_TMPL.format(vb=vb, rbat=rbat, lw=lw, vto=vto, esr_bulk=esr, c_bulk=cb, extra_load=xload))
    t45 = (r.get("t_vgs45", 0) - 1e-6) * 1e3 if "t_vgs45" in r else -1
    t80 = (r.get("t_vgs80", 0) - 1e-6) * 1e3 if "t_vgs80" in r else -1
    print(f"  {tag:16s}: Vbus_pk={r.get('vbus_pk',0):5.2f}V Inrush={r.get('inrush_pk',0):6.1f}A "
          f"Pq7_pk={r.get('pq7_pk',0):6.1f}W Eq7={r.get('eq7_mj',0):5.2f}mJ "
          f"Itvs={r.get('itvs_pk',0):5.2f}A Etvs={r.get('etvs_mj',0):5.2f}mJ t(Vgs=4.5V)={t45:.2f}ms t(8V)={t80:.2f}ms")

print("\n=== TEST 2B: 逆接続ホットプラグ過渡 & 高温リーク電流時のVBUS負電圧検証 ===")
REV_TMPL = """* Reverse polarity hot-plug & steady-state IDSS leakage
* J1.1 (vbus_ext) = 0V, J1.2 (bminus) steps from 0V to +VB (reverse 6S = 25.2V)
.param VB={vb} TR={tr} VTO={vto} IDSS={idss}
Vrev bminus0 vbus_ext PULSE(0 {{VB}} 1u {{TR}} {{TR}} 20m 40m)
Rbat vbus_ext vbus 12m
Lwire bminus0 bminus 0.5u Rpar=100
* Q7 (Drain=bminus, Source=0=GND) + IDSS leakage current source
M7 bminus g7 0 0 Q7FET
Ileak bminus 0 {{IDSS}}
R40 vbus g7 100k
D10 0 g7 BZT52C12
* Board components between vbus and GND(0)
D1 0 vbus D_TVS_FWD
* 3x half-bridge body diodes (2 in series from GND->SHx->VBUS)
Dbr 0 vbus D_2BODY
* DRV8323 VM & VIN substrate ESD diodes (turn on around -0.55V, abs max -0.3V!)
Ddrv 0 vbus D_SUB
Rdiv vbus 0 105.6k
Rnshdn vbus 0 100k
Cbk vbus 0 300u Rser=10m
Ccer vbus 0 12u Rser=2m
.model Q7FET VDMOS(Rg=1.2 Vto={{VTO}} Kp=121 Rd=1.4m Rs=0.4m Rb=1.5m Cgdmax=0.35n Cgdmin=0.028n A=0.6 Cgs=3.55n Cjo=4.5n M=0.42 VJ=0.8 Is=2p N=1.05 TT=15n BV=66 Ibv=1m)
.model BZT52C12 D(Is=1n Rs=5 N=1.1 Cjo=180p Vj=0.7 M=0.4 Bv=12.0 Ibv=5m)
.model D_TVS_FWD D(Is=50n N=1.15 Rs=0.05 Cjo=900p)
.model D_2BODY D(Is=2p N=2.1 Rs=5m Cjo=2n)
.model D_SUB D(Is=1p N=1.05 Rs=2)
.options reltol=1e-4 abstol=1e-8 vntol=1e-6
.tran 0 15m 0 1u
.meas TRAN vgs7_pk MAX V(g7) FROM 0.5u TO 100u
.meas TRAN iq7_pk MAX -I(Lwire) FROM 0.5u TO 100u
.meas TRAN vbus_min_tr MIN V(vbus) FROM 0.5u TO 500u
.meas TRAN vbus_ss FIND V(vbus) AT 14m
.meas TRAN idrv_sub_ua MAX I(Ddrv)*1e6 FROM 1m TO 15m
.end
"""

rev_cases = [
    ("Rev_25C_typ",    25.2, "20n",  1.6,  "0.1u"),
    ("Rev_25C_maxIDSS",25.2, "20n",  1.2,  "10u"),
    ("Rev_100C_typ",   25.2, "20n",  0.85, "3u"),
    ("Rev_125C_typ",   25.2, "20n",  0.70, "10u"),
    ("Rev_125C_max",   25.2, "20n",  0.70, "250u"),
]

for tag, vb, tr, vto, idss in rev_cases:
    r = run_lt("rev_" + tag, REV_TMPL.format(vb=vb, tr=tr, vto=vto, idss=idss))
    print(f"  {tag:16s}: Vgs7_pk={r.get('vgs7_pk',0):+5.2f}V Iq7_tr={r.get('iq7_pk',0):6.2f}A "
          f"Vbus_min_tr={r.get('vbus_min_tr',0)*1e3:+6.1f}mV Vbus_steady={r.get('vbus_ss',0)*1e3:+6.1f}mV "
          f"Idrv_sub={r.get('idrv_sub_ua',0):5.2f}uA")

# ==============================================================================
# TEST 3: モーター端子短絡（Phase-to-GND / Phase-to-Phase）+ VDS_OCP 4us遮断＆アバランシェ検証
# ==============================================================================
print("\n=== TEST 3: 短絡保護過渡（4usデグリッチ + DRVソフトシャットダウン vs アバランシェ耐量） ===")
SC_TMPL = """* Short-circuit from High-Side FET (Q1) to GND (or via LS Q2) with 4us VDS_OCP deglitch
.param VB=25.2 LSHRT={lshrt} RSHRT={rshrt} ISNK_OFF={isnk_off} RDS_F={rds_f}
Vb bat 0 {{VB}}
Rb bat b1 12m
Lb b1 vb 0.8u Rpar=100
Cbk vb 0 300u Rser=10m
Ccer vb dh 8u Rser=3m
Ld vb dh 1.2n Rpar=50
M1 dh gh sw sw FET
Lsn1 dh sn1a 1.2n Rpar=100
Rsn1 sn1a sn1b 2.2
Csn1 sn1b sw 2.0n
* Short path from motor pad (sw) to GND
Lsc sw sc1 {{LSHRT}} Rpar=200
Rsc sc1 0 {{RSHRT}}
* Gate drive: ON at t=1u, VDS exceeds 0.26V almost immediately -> turns OFF at t = 1u + 4.2u = 5.2u with soft sink ISNK_OFF
Bgh sw gh I=if(time < 5.2u, limit(4*(10.5-V(gh,sw)), -120m, 60m), limit(-4*V(gh,sw), -ISNK_OFF, 0))
* Avalanche clamp at BV=64V (NTMFS5C628NL rated 60V min, typ ~65V)
Bav dh sw I=if(V(dh,sw)>64, (V(dh,sw)-64)/0.02, 0)
.model FET VDMOS(Rg=1.2 Vto=1.4 Kp=121 Rd={{1.4m*RDS_F}} Rs={{0.4m*RDS_F}} Rb=1.5m Cgdmax=0.35n Cgdmin=0.028n A=0.6 Cgs=3.55n Cjo=4.5n M=0.42 VJ=0.8 Is=2p TT=15n BV=65 Ibv=10m)
.options reltol=1e-3 abstol=1e-6 vntol=1e-4
.tran 0 15u 0 2n
.meas TRAN isc_pk MAX I(Lsc)
.meas TRAN vds_pk MAX V(dh,sw)
.meas TRAN ef_mj INTEG (V(dh,sw)*(I(Lsc))*1000) FROM 1u TO 15u
.meas TRAN eav_mj INTEG (V(dh,sw)*I(Bav)*1000) FROM 5u TO 15u
.end
"""

sc_cases = [
    ("BoardShort_0u15H_soft20m", "0.15u", "5m",  "20m",  1.0),
    ("BoardShort_0u15H_fast120m","0.15u", "5m",  "120m", 1.0),
    ("WireShort_0u5H_soft20m",   "0.50u", "10m", "20m",  1.0),
    ("WireShort_0u5H_fast120m",  "0.50u", "10m", "120m", 1.0),
    ("WireShort_2u0H_soft20m",   "2.00u", "20m", "20m",  1.0),
    ("BoardShort_125C_soft20m",  "0.15u", "5m",  "20m",  1.55),
]

for tag, ls, rs, isoff, rf in sc_cases:
    r = run_lt("sc_" + tag, SC_TMPL.format(lshrt=ls, rshrt=rs, isnk_off=isoff, rds_f=rf))
    print(f"  {tag:26s}: Isc_pk={r.get('isc_pk',0):6.1f}A Vds_pk={r.get('vds_pk',0):5.1f}V "
          f"Efet_tot={r.get('ef_mj',0):6.2f}mJ E_avalanche={r.get('eav_mj',0):5.2f}mJ")
