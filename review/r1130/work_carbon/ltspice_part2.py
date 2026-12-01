"""LTspice検証スイート 第2弾:
1) 正接続ホットプラグ & 走行中電源瞬断(チャタリング)復帰時のQ7 SOA・過渡熱エネルギー
2) SPx負側スパイクのモデル感度・スナバ変更(1R+4.7n -> 2.2R+2.2n)影響・継続時間(ns)計測
3) DRV8323内蔵5V降圧(0.7MHz)のC14(CCTC 2.2uF 100V) DCバイアス劣化時のVIN/SW波形
4) 50A遮断・電池外れ(ヒューズ断)時のVBUSサージとSMBJ30Aのストレス
"""
import math
import os
import re
import subprocess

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
    return res, txt

# ==============================================================================
# 1. 正接続ホットプラグ & 走行中チャタリング復帰 (Q7 SOA / 突入電流 / VBUS跳ね)
# ==============================================================================
print("=== 1. 正接続ホットプラグ & 走行中瞬断再投入 (Q7 SOA・VBUSオーバーシュート) ===")
HP_NET = """* Positive hot-plug and contact bounce
.param VB={vb} RBAT={rbat} LW={lw} VTO={vto}
Vsrc batp bminus PULSE(0 {{VB}} 1u 20n 20n 50m 100m)
Rbat batp b1 {{RBAT}}
Lwire b1 vbus {{LW}} Rpar=200
M7 bminus g7 0 0 Q7FET
R40 vbus g7 100k
D10 0 g7 BZT52C12
D1 0 vbus D_FWD
Btvs vbus 0 I=if(V(vbus)>33.5, (V(vbus)-33.5)/1.20, 0)
Lbk vbus nb1 3n Rpar=50
Rbk nb1 nb2 {esr_bulk}
Cbk nb2 0 {c_bulk}
Lcer vbus nc1 1n Rpar=20
Rcer nc1 nc2 2m
Ccer nc2 0 12u
Rdiv vbus 0 51.3k
{extra_load}
.model Q7FET VDMOS(Rg=1.2 Vto={{VTO}} Kp=121 Rd=1.4m Rs=0.4m Rb=1.5m Cgdmax=0.35n Cgdmin=0.028n A=0.6 Cgs=3.55n Cjo=4.5n M=0.42 VJ=0.8 Is=2p N=1.05 TT=15n BV=66 Ibv=1m)
.model BZT52C12 D(Is=1n Rs=5 N=1.1 Cjo=180p Vj=0.7 M=0.4 Bv=12.0 Ibv=5m)
.model D_FWD D(Is=50n N=1.15 Rs=0.05 Cjo=900p)
.options reltol=1e-3 abstol=1e-6 vntol=1e-4
.tran 0 3m 0 0.2u
.meas TRAN vbus_pk MAX V(vbus)
.meas TRAN inrush_pk MAX I(Lwire)
.meas TRAN vds7_pk MAX (-V(bminus))
.meas TRAN pq7_pk MAX ((-V(bminus))*I(Lwire))
.meas TRAN eq7_mj INTEG ((-V(bminus))*I(Lwire)*1000) FROM 0 TO 3m
.meas TRAN itvs_pk MAX I(Btvs)
.meas TRAN etvs_mj INTEG (V(vbus)*I(Btvs)*1000) FROM 0 TO 3m
.meas TRAN t_vgs45 WHEN V(g7)=4.5 RISE=1
.meas TRAN t_vgs80 WHEN V(g7)=8.0 RISE=1
.end
"""

hp_cases = [
    ("6S_lowZ_0u3H",   25.2, "10m", "0.3u", 1.6, "10m", "300u", ""),
    ("6S_lowZ_1uH",    25.2, "10m", "1.0u", 1.6, "10m", "300u", ""),
    ("6S_lowZ_3uH",    25.2, "15m", "3.0u", 1.6, "10m", "300u", ""),
    ("6S_cold_ESR2x",  25.2, "10m", "1.0u", 2.0, "20m", "240u", ""),
    ("3S_10V_1uH",     10.0, "15m", "1.0u", 2.0, "10m", "300u", ""),
    ("6S_bounce_30A",  25.2, "12m", "1.0u", 2.0, "10m", "300u", "Iload vbus 0 PULSE(0 30 2u 1u 1u 3m 10m)"),
    ("6S_bounce_50A",  25.2, "12m", "1.0u", 2.0, "10m", "300u", "Iload vbus 0 PULSE(0 50 2u 1u 1u 3m 10m)"),
    ("3S_bounce_50A",  10.0, "12m", "1.0u", 2.0, "10m", "300u", "Iload vbus 0 PULSE(0 50 2u 1u 1u 3m 10m)"),
]

for tag, vb, rbat, lw, vto, esr, cb, xload in hp_cases:
    r, _ = run_lt("hp2_" + tag, HP_NET.format(vb=vb, rbat=rbat, lw=lw, vto=vto, esr_bulk=esr, c_bulk=cb, extra_load=xload))
    t45 = (r.get("t_vgs45", 1e-6) - 1e-6) * 1e3
    t80 = (r.get("t_vgs80", 1e-6) - 1e-6) * 1e3
    # ZthJC at t ~ 0.5ms is ~0.16 C/W, at 0.1ms is ~0.07 C/W -> rough peak dTj ~ Eq7 / C_th_die (C_th_die ~ 1.5 mJ/K for 100us, ~4 mJ/K for 1ms)
    print(f"  {tag:15s}: Vbus_pk={r.get('vbus_pk',0):5.2f}V Inrush={r.get('inrush_pk',0):6.1f}A "
          f"Vds7_pk={r.get('vds7_pk',0):4.2f}V Pq7_pk={r.get('pq7_pk',0):6.1f}W Eq7={r.get('eq7_mj',0):6.2f}mJ "
          f"Itvs={r.get('itvs_pk',0):5.2f}A Etvs={r.get('etvs_mj',0):5.2f}mJ t4.5V={t45:.2f}ms t8V={t80:.2f}ms")

# ==============================================================================
# 2. SPx 負側スパイクの詳細分解 (旧スナバ1R+4.7n vs 現スナバ2.2R+2.2n, 既存VDMOS vs Fig7 VDMOS, パルス幅ns)
# ==============================================================================
print("\n=== 2. SPx 負側スパイク要因分解 & -1V / -3V 超過継続時間(ns) ===")
SPX_NET = """* SPx negative spike comparison & pulse width measurement
.param VB=25.2 IL=50 IS={isrc} IK={isnk} LD={ld} LSW={lsw} LSH={lsh} LRET={lret} L45={l45}
Vb bat 0 {{VB}}
Rb bat b1 10m
Lb b1 vb 1u Rpar=100
Lbk vb k1 8n Rpar=100
Rbk k1 k2 30m
Cbk k2 0 100u
Lk2 vb k3 10n Rpar=100
Rk2 k3 k4 15m
Ck2 k4 0 200u
Lc1 vb c1 0.35n Rpar=100
Rc1 c1 c2 4m
Cc1 c2 gl0 1.5u
Lc2 vb c3 0.5n Rpar=100
Rc3 c3 c4 15m
Cc2 c4 gl0 0.09u
Lret gl0 0 {{LRET}} Rpar=100
L45 dh n45 {{L45}} Rpar=100
R45 n45 n45b 5m
C4560 n45b sp {c45v}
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
Lsn1 dh sn1a 1n Rpar=100
Rsn1 sn1a sn1b {rsn}
Csn1 sn1b sw {csn}
Lsn2 sw sn2a 1n Rpar=100
Rsn2 sn2a sn2b {rsn}
Csn2 sn2b sp {csn}
Lgh gh0 gha 30n Rpar=100
Rgh gha ghi 1.2
Bgh sw gh0 I=limit(4*(V(ch)*10.5-V(gh0,sw)), -(IK+V(cl)*2), IS)
Lpg pg 0 3n Rpar=100
Bgl pg gl00 I=limit(4*(V(cl)*10.5-V(gl00,pg)), -(IK+V(ch)*2), IS)
Lgl1 gl00 gld 7n Rpar=100
Lcl pg dcla 1.2n Rpar=50
Dcl dcla gld RB160M30
Lgl2 gld gla 25n Rpar=100
Rgl gla gli 1.2
Vch ch 0 PULSE(0 1 3u 5n 5n 4u 100u)
Vcl cl 0 PULSE(1 0 1.5u 5n 5n 7.5u 100u)
Iload sw 0 {{IL}}
Cp sw 0 100p
{fet_model}
.model RB160M30 D(Is=8u Rs=0.065 N=1.08 Cjo=65p M=0.4 Vj=0.5 Bv=35)
.options reltol=1e-3 abstol=1e-6 vntol=1e-4 cshunt=1e-15
.tran 0 12u 0 0.2n
.meas TRAN sp_min MIN V(sp) FROM 1u TO 12u
.meas TRAN sw_min MIN V(sw) FROM 1u TO 12u
.meas TRAN vdsl_pk MAX V(dli,sli) FROM 1u TO 12u
* Total time V(sp) spends below -1.0V and below -3.0V (in ns)
.meas TRAN t_sp_lt1v_ns INTEG (if(V(sp)<-1.0, 1e9, 0)) FROM 1u TO 12u
.meas TRAN t_sp_lt3v_ns INTEG (if(V(sp)<-3.0, 1e9, 0)) FROM 1u TO 12u
.meas TRAN t_sw_lt5v_ns INTEG (if(V(sw)<-5.0, 1e9, 0)) FROM 1u TO 12u
.meas TRAN t_sw_lt7v_ns INTEG (if(V(sw)<-7.0, 1e9, 0)) FROM 1u TO 12u
.end
"""

M_OLD = ".model FET VDMOS(Rg=0 Vto=2.1 Kp=121 Rd=1.4m Rs=0.4m Rb=1.5m Cgdmax=0.9n Cgdmin=0.028n A=1.2 Cgs=3.55n Cjo=9.5n M=0.5 VJ=0.8 Is=1p TT=15n BV=66 Ibv=1m Rds=10Meg)"
M_FIG7 = ".model FET VDMOS(Rg=0 Vto=1.6 Kp=121 Rd=1.4m Rs=0.4m Rb=1.5m Cgdmax=0.35n Cgdmin=0.028n A=0.6 Cgs=3.55n Cjo=4.5n M=0.42 VJ=0.8 Is=1p TT=15n BV=66 Ibv=1m Rds=10Meg)"
M_125C = ".model FET VDMOS(Rg=0 Vto=0.7 Kp=90 Rd=2.17m Rs=0.62m Rb=1.8m Cgdmax=0.35n Cgdmin=0.028n A=0.6 Cgs=3.55n Cjo=4.5n M=0.42 VJ=0.8 Is=10n TT=22n BV=68 Ibv=1m Rds=10Meg)"

P1X = dict(ld="0.9n", lsw="0.2n", lsh="0.8n", lret="0.5n", l45="0.7n")
P2X = dict(ld="1.8n", lsw="0.4n", lsh="1.6n", lret="1.0n", l45="1.4n")

spx_cases = [
    ("oldMod_1R_4n7_1x",  M_OLD,  "1.0", "4.7n", "0.6u", "60m", "120m", P1X),
    ("oldMod_2R2_2n2_1x", M_OLD,  "2.2", "2.0n", "1.2u", "60m", "120m", P1X),
    ("oldMod_1R_4n7_2x",  M_OLD,  "1.0", "4.7n", "0.6u", "60m", "120m", P2X),
    ("oldMod_2R2_2n2_2x", M_OLD,  "2.2", "2.0n", "1.2u", "60m", "120m", P2X),
    ("fig7_2R2_2n2_1x",   M_FIG7, "2.2", "2.0n", "1.2u", "60m", "120m", P1X),
    ("fig7_2R2_2n2_2x",   M_FIG7, "2.2", "2.0n", "1.2u", "60m", "120m", P2X),
    ("125C_2R2_2n2_1x",   M_125C, "2.2", "2.0n", "1.2u", "60m", "120m", P1X),
    ("125C_2R2_2n2_2x",   M_125C, "2.2", "2.0n", "1.2u", "60m", "120m", P2X),
    ("125C_idrv18k_2x",   M_125C, "2.2", "2.0n", "1.2u", "30m", "60m",  P2X),
]

for tag, mod, rsn, csn, c45v, isrc, isnk, par in spx_cases:
    r, _ = run_lt("spx_" + tag, SPX_NET.format(fet_model=mod, rsn=rsn, csn=csn, c45v=c45v, isrc=isrc, isnk=isnk, **par))
    print(f"  {tag:19s}: SPmin={r.get('sp_min',0):6.2f}V (<-1V: {r.get('t_sp_lt1v_ns',0):5.1f}ns, <-3V: {r.get('t_sp_lt3v_ns',0):4.1f}ns) | "
          f"SWmin={r.get('sw_min',0):6.2f}V (<-5V: {r.get('t_sw_lt5v_ns',0):4.1f}ns) | Vdsl={r.get('vdsl_pk',0):5.1f}V")

# ==============================================================================
# 3. DRV8323内蔵 5V降圧 (0.7MHz) C14(CCTC 2.2uF 100V) DCバイアス劣化時の過渡
# ==============================================================================
print("\n=== 3. 5V降圧レギュレータ (C14 DCバイアス劣化 & 0.6A最大負荷 & TVSクランプ48V入力時) ===")
BUCK_NET = """* DRV8323R buck with C14 DC-bias variation & 48V surge input
Vin vi 0 {vin}
Rb vi b0 20m
Lb b0 bus 50n Rpar=10
Cblk bus cb 300u
Rblk cb 0 10m
Lc bus c1 6n Rpar=50
C13 c1 c13 {c13_eff}
R13 c13 g0 8m
* C14 (2.2uF 100V 1210 CCTC) near VIN/BGND
Cin c1 c2 {c14_eff}
Rc c2 g0 5m
Lloop c1 vin {lloop} Rpar=10
S1 vin sw ctl 0 SW
Dbody sw vin DB
Coss vin sw 100p
Cpin vin g0 100p
Vctl ctl 0 PULSE(0 1 100n 4n 4n {ton} {per})
Lw sw k 1.5n Rpar=50
D3 gd k SS16
Ld 0 gd 1.5n Rpar=50
Lg g0 0 0.8n Rpar=50
Cs sw 0 60p
L1 sw out 22u Rser=0.10
Co out 0 {c18_eff} Rser=5m
Iload out 0 {iload}
.model SW SW(Ron=0.9 Roff=1Meg Vt=0.5 Vh=-0.4)
.model SS16 D(Is=5u Rs=0.045 Cjo=180p N=1.08 Bv=65)
.model DB D(Is=1n Rs=0.5 Cjo=20p N=1.2)
.ic V(out)=5.02
.tran 0 120u 80u 0.5n
.meas TRAN sw_min MIN V(sw)
.meas TRAN sw_lt_m03_ns INTEG (if(V(sw)<-0.3, 1e9, 0)) FROM 100u TO 101.43u
.meas TRAN sw_lt_m20_ns INTEG (if(V(sw)<-2.0, 1e9, 0)) FROM 100u TO 101.43u
.meas TRAN vin_pk MAX V(vin)
.meas TRAN vin_pp PP V(vin)
.meas TRAN vout_pp PP V(out)
.meas TRAN il1_pk MAX I(L1)
.end
"""

buck_cases = [
    ("25V_nom_0A3",    25.2, "5u", "1.3u", "4n",  "290n", "1428n", "12u", 0.30),
    ("25V_lowC14_0A6", 25.2, "3u", "0.4u", "8n",  "310n", "1428n", "10u", 0.60),
    ("48V_clamp_0A6",  48.4, "2u", "0.25u","8n",  "160n", "1428n", "10u", 0.60),
    ("10V_min_0A6",    10.0, "7u", "1.8u", "4n",  "780n", "1428n", "12u", 0.60),
]
for tag, vin, c13, c14, ll, ton, per, c18, il in buck_cases:
    r, _ = run_lt("bk_" + tag, BUCK_NET.format(vin=vin, c13_eff=c13, c14_eff=c14, lloop=ll, ton=ton, per=per, c18_eff=c18, iload=il))
    print(f"  {tag:16s}: VIN_pk={r.get('vin_pk',0):5.2f}V VIN_pp={r.get('vin_pp',0):4.2f}V SW_min={r.get('sw_min',0):5.2f}V "
          f"(<-2V: {r.get('sw_lt_m20_ns',0):4.1f}ns) IL1_pk={r.get('il1_pk',0):4.2f}A Vout_pp={r.get('vout_pp',0)*1e3:4.1f}mV")
