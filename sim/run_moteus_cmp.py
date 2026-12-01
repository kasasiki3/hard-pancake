"""moteus r5 と固いパンケーキのSPx・GLx・VDSの比較（2026-12-01）。sim/bridge_sim.py と同じハーフブリッジの近似モデルに両方の値を入れ、
25.2V・50A・電流の向き2つ・寄生1倍/2倍（LD・LSW・LSH・LRET・L45を2倍、sim/run/H73_x2_* と同じ）で回す。

moteus r5 の値は mjbots/moteus の hw/r5（KiCad、48464bf、2026-11-30）と fw/drv8323.h から拾った:
  ゲートドライバ DRV8353S（SPxの絶対最大は200nsで±5V、GLxは200nsで−5V。DRV8323は±3V・GLx −1.5V）
  FET TPH2R506PL（Ciss 4180p・Crss 60p・Coss 770p @30V、Qg 60nC、Qgd 11nC、rg 0.6Ω、trr 49ns・Qrr 57nC）
  駆動 family 4 = r5: 高側 50mA/100mA、低側 50mA/300mA（DRV8353の表の値）、ゲート抵抗 3.3Ω（R9・R10 等）
  低側ゲート–GNDに BAT41KFILM（D2、ゲート抵抗のFET側）、V+–SPに0.1µF 100V 1206（C21、パンケーキのC45にあたる）、スナバなし
  セラミック 10µF 50V 1206×12（各相3個がFETの真下の裏面、残りは他の相）、基板に電解なし
  ゲート線 A相: 高側 21.4mm（GHA 10.0＋R10→Q1 11.4）、低側 9.8mm（GLA 2.8＋R9→Q2 7.0）。表面とIn1のGNDの間は0.1mm
電力ループの寄生は、パンケーキの見積もり（H73、表面–In1 約0.21mm）と同じ考え方（L≈μ0·h·長さ/幅＋部品のESL）で置いた推定値。
"""
import os, re, subprocess
HERE = os.path.dirname(os.path.abspath(__file__))
LT = os.path.expandvars(r"%LOCALAPPDATA%\Programs\ADI\LTspice\LTspice.exe")
OUT = os.path.join(HERE, "run")
os.makedirs(OUT, exist_ok=True)

NET = """* half bridge (moteus r5 / pancake compare)
.param LPK=0.3n LCAP={lcap} LD={ld} LSW={lsw} LSH={lsh} LRET={lret} LPG={lpg} IL={il} VB=25.2
Vb bat 0 {{VB}}
Rb bat b1 10m
Lb b1 vb 1u Rpar=100
{bulk}
Lc1 vb c1 {{LCAP}} Rpar=100
Rc1 c1 c2 {rc1}
Cc1 c2 gl0 {cc1}
Lret gl0 0 {{LRET}} Rpar=100
Ld vb dh {{LD}} Rpar=100
Lhd dh dhi {{LPK}} Rpar=100
M1 dhi ghi shi shi FET
Lhs shi sw {{LPK}} Rpar=100
Lsw sw dl {{LSW}} Rpar=100
Lld dl dli {{LPK}} Rpar=100
M2 dli gli sli sli FET
Lls sli sp {{LPK}} Rpar=100
Rsh sp sn 0.5m
Lsh sn 0 {{LSH}} Rpar=100
* VBUS-SP の小容量（パンケーキ C45＋C60、moteus C21）
L45 dh n45 {l45} Rpar=100
C45 n45 sp {c45}
{snub}
* gate lines（DRV→タップ→FET。タップに低側ゲートのクランプ）
Lgh gh0 gha {lgh} Rpar=100
Rgh gha ghi {rgh}
Lgl1 gl00 tap {lgl1} Rpar=100
Rgl1 tap tapr {rgl_pre}
Lgl2 tapr gla {lgl2} Rpar=100
Rgl gla gli {rgl}
Lcl {clamp_node} kcl {lcl} Rpar=100
Dcl {clamp_ref} kcl DCL
.model DCL {dmodel}
Bgh sw gh0 I=limit(4*(V(ch)*10.5-V(gh0,sw)), -({hk}+V(cl)*2), {hs})
Lpg pg 0 {{LPG}} Rpar=100
Bgl pg gl00 I=limit(4*(V(cl)*10.5-V(gl00,pg)), -({lk}+V(ch)*2), {ls})
Vch ch 0 PULSE(0 1 3u 5n 5n 4u 100u)
Vcl cl 0 PULSE(1 0 1.5u 5n 5n 7.5u 100u)
Iload {ldir}
Cp sw 0 100p
.model FET {fet}
.options reltol=2e-3 abstol=1e-6 vntol=1e-4 cshunt=1e-15
.tran 0 12u 0 1n
.meas TRAN vdsl_pk MAX V(dli,sli) FROM 1u TO 12u
.meas TRAN vdsh_pk MAX V(dhi,shi) FROM 1u TO 12u
.meas TRAN sp_min MIN V(sp) FROM 1u TO 12u
.meas TRAN gl_min MIN V(gl00,pg) FROM 1u TO 12u
.meas TRAN gl_bump MAX V(gli,sli) FROM 3u TO 7u
.meas TRAN gh_bump MAX V(ghi,shi) FROM 9u TO 12u
.meas TRAN sw_min MIN V(sw) FROM 1u TO 12u
.end
"""

# パンケーキ（sim/run/H73_nom_A_10 と review/r1130 の glc_rerun (c) と同じ: スナバ 2.2Ω＋2.2nF、D7〜D9 は宏嘉诚 RB160M-30 の最大VF）
PANCAKE = dict(
    lcap=".35n", ld=".9n", lsw=".2n", lsh=".8n", lret=".5n", lpg="3n", rc1="4m", cc1="1.5u",
    bulk="Lbk vb k1 8n Rpar=100\nRbk k1 k2 30m\nCbk k2 0 100u\nLk2 vb k3 10n Rpar=100\nRk2 k3 k4 15m\nCk2 k4 0 200u\n"
         "Lc2 vb c3 0.5n Rpar=100\nRc2 c3 c4 15m\nCc2 c4 gl0 0.09u",
    l45=".8n", c45="0.8u",
    snub="Rsh1 dh s1 2.2\nLsh1 s1 s1b 1n\nCsh1 s1b sw 2.2n\nRsl1 dl s2 2.2\nLsl1 s2 s2b 1n\nCsl1 s2b sp 2.2n",
    lgh="35n", rgh="1.2", lgl1="10.79n", rgl_pre="1m", lgl2="29.93n", rgl="1.2",
    clamp_node="tap", clamp_ref="pg", lcl="1.70n", dmodel="D(Is=5.7u N=1.3 Rs=.144 Cjo=200p M=.4 VJ=.35 Bv=33)",
    hs="60m", hk="120m", ls="60m", lk="120m",
    fet="VDMOS(Rg=0 Vto=2.1 Kp=121 Rd=1.4m Rs=0.4m Rb=1.5m Cgdmax=0.9n Cgdmin=0.028n A=1.2 Cgs=3.55n Cjo=9.5n M=0.5 VJ=0.8 Is=1p TT=15n BV=66 Ibv=1m Rds=10Meg)")

# moteus r5（A相）。寄生は推定:
#  LCAP: 各相の10µF×3がQ1のドレインの真下（裏面）、ビア約25本で表面へ → ESL 0.5nH/3＋ビア → 0.25nH。DCバイアスで1個約5µF（推定）→15µF、ESR 1.5mΩ
#  LD: バンクのノード→高側ドレイン 0.2nH（真下のビア）。LSW: 高側ソース→低側ドレイン、表面4mm×幅5mm、h=0.1mm → 0.1nH
#  LSH: シャント1206のESL（約0.35nH、推定）＋GND端のビア約20本 → 0.45nH。LRET: GNDプレーン（In1、表面から0.1mm）→ 0.3nH
#  LPG: DRVのPGND（露出パッドのビア）→プレーン→シャントのGND端 約8mm → 1.5nH（パンケーキは約40mmで3nH）
#  他の相のセラミック9個（約45µF）と基板外の電源線は Lk2・Lb で
MOTEUS = dict(
    lcap=".25n", ld=".2n", lsw=".1n", lsh=".45n", lret=".3n", lpg="1.5n", rc1="1.5m", cc1="15u",
    bulk="Lk2 vb k3 2n Rpar=100\nRk2 k3 k4 1m\nCk2 k4 0 45u",
    l45=".6n", c45="0.08u", snub="",
    # ゲート線は1nH/mm（パンケーキのH73の _10 と同じ）。高側 21.4mm＋3.3Ω＋rg 0.6Ω。低側は GLA 2.8mm→R9 3.3Ω→D2のタップ→Q2 7.0mm
    lgh="21.4n", rgh="3.9", lgl1="2.8n", rgl_pre="3.3", lgl2="7.0n", rgl="0.6",
    clamp_node="tap", clamp_ref="0", lcl="0.5n", dmodel="D(Is=5.1e-10 N=1.2 Rs=1.9 Cjo=2p Bv=100)",    # BAT41KFILM（sim/run_glclamp.py と同じ）
    hs="50m", hk="100m", ls="50m", lk="300m",
    # TPH2R506PL: Cgs≈Ciss−Crss、Cgdmin≈Crss(30V) 60p、Cgdmax はQgd 11nC（パンケーキのFETは4.5nC@48V・0.9n）から比で 2.2n、
    # Cjo は Coss 770p@30V（M=.5 VJ=.8）から 4.8n。Rd・Rs・Rb・Kp・TT はRDS(on)（1.9/2.5mΩ）とQrr（57nC）が近いのでパンケーキと同じ
    fet="VDMOS(Rg=0 Vto=2.0 Kp=121 Rd=1.4m Rs=0.4m Rb=1.5m Cgdmax=2.2n Cgdmin=0.06n A=1.2 Cgs=4.1n Cjo=4.8n M=0.5 VJ=0.8 Is=1p TT=15n BV=66 Ibv=1m Rds=10Meg)")

X2 = ("ld", "lsw", "lsh", "lret", "l45")    # sim/run/H73_x2_* と同じ（C45の経路も2倍）


def dbl(v):
    return "%gn" % (2 * float(v.rstrip("n")))


def run(tag, base, sign, x2, il=50):
    d = dict(base)
    if x2:
        for k in X2:
            d[k] = dbl(d[k])
    d["il"] = il
    d["ldir"] = "sw 0 {IL}" if sign > 0 else "0 sw {IL}"
    f = os.path.join(OUT, "MC_" + tag + ".cir")
    open(f, "w").write(NET.format(**d))
    subprocess.run([LT, "-b", f], timeout=300, creationflags=0x08000000)
    t = open(f[:-4] + ".log", "rb").read()
    t = t.decode("utf-16-le" if b"\0" in t[:40] else "utf-8", "ignore")
    m = {a.lower(): float(b) for a, b in re.findall(r"(?im)^(\w+):.*?=\s*([-\d.e+]+)", t)}
    print("%-26s sp_min=%6.2f gl_min=%6.2f vdsl_pk=%5.1f vdsh_pk=%5.1f gl_bump=%5.2f gh_bump=%5.2f" % (
        tag, m.get("sp_min", 0), m.get("gl_min", 0), m.get("vdsl_pk", 0), m.get("vdsh_pk", 0), m.get("gl_bump", 0), m.get("gh_bump", 0)), flush=True)
    return m


if __name__ == "__main__":
    for name, base in (("pancake", PANCAKE), ("moteus_r5", MOTEUS)):
        for x2 in (False, True):
            for s in (1, -1):
                run("%s_%s_%s" % (name, "x2" if x2 else "x1", "out" if s > 0 else "in"), base, s, x2)
