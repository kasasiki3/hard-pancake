"""逆接保護Q7(NTMFS5C628NL, R40 100k VBUS→ゲート, D10 BZT52C12 ゲート→GND)の挿抜シミュレーション。
FETモデルは sim/loopL/spx_extracted.fet(25℃) (Qg等がデータシートより小さいので、ゲート時定数はCiss=3.6nF相当のCgsで見る)。
ケース: normal=正しく挿す、rev=逆挿し(キャパシタ空)、revc=逆挿し(キャパシタ25Vに充電済みのまま電池を外して直後に逆挿し)、
        off=通電中(25V、30A負荷)で電池の+を抜く(電源断)、regen=通電中に回生で VBUS を30Vへ上げ電池を切る
"""
import os, re, subprocess, sys
sys.path.insert(0, r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\sim\loopL")
import spx_extracted as S
LT = os.path.expandvars(r"%LOCALAPPDATA%\Programs\ADI\LTspice\LTspice.exe")
W = os.path.dirname(os.path.abspath(__file__))


def run(name, net):
    f = os.path.join(W, "q7", name + ".cir"); os.makedirs(os.path.dirname(f), exist_ok=True)
    open(f, "w", encoding="utf-8").write(net)
    subprocess.run([LT, "-b", f], timeout=600, creationflags=0x08000000)
    t = open(f[:-4] + ".log", "rb").read(); t = t.decode("utf-16-le" if b"\0" in t[:40] else "utf-8", "ignore")
    m = {a.lower(): float(b) for a, b in re.findall(r"(?im)^(\w+):.*?(?: AT |=)\s*([-\d.e+]+)\s*$", t)}
    return m, t


def netlist(case, vb=25.2, rb=20e-3, lp=1.0e-6, lm=0.5e-6, temp=25, vth_shift=0.0):
    rev = case in ("rev", "revc")
    s = ["* Q7 plug test case=%s" % case, ".param VB=%g" % vb]
    s += ["Vb bp 0 {VB}", "Rb bp bp1 %g" % rb, "Lp bp1 plug_p %gn" % (lp * 1e9), "Lm 0 plug_m %gn" % (lm * 1e9)]
    # 接点: 100µsで閉じる(オン抵抗1mΩ)
    s += ["Vsw sw 0 PWL(0 0 99.9u 0 100u 1)", ".model SW SW(Ron=1m Roff=100Meg Vt=0.5 Vh=0.01)"]
    if case in ("normal", "rev", "revc"):
        pv, pd = ("vbus", "dq") if not rev else ("dq", "vbus")   # plug_p→(VBUS|Q7ドレイン)  plug_m→(Q7ドレイン|VBUS)
        mm = "dq" if not rev else "vbus"
        s += ["S1 plug_p %s sw 0 SW" % ("vbus" if not rev else "dq"), "S2 plug_m %s sw 0 SW" % ("dq" if not rev else "vbus")]
    elif case == "off":     # 通電中、100µsで電池の+側を抜く(接点が開く)
        s += ["Vsw2 sw2 0 PWL(0 1 99.9u 1 100u 0)", "S1 plug_p vbus sw2 0 SW", "S2 plug_m dq sw2 0 SW"]
    # 基板
    s += ["M7 dq g bgnd bgnd FET", S.fet(temp),
          "R40 vbus g 100k", "Dz bgnd g DZ", ".model DZ D(Is=1e-12 Rs=15 BV=12 IBV=5m N=1)",
          "D1 bgnd vbus TVS", ".model TVS D(Is=1n Rs=1.1 BV=34 IBV=1m Cjo=2n N=1.2)",
          "Lel vbus e1 2n", "Rel e1 e2 7.3m", "Cel e2 bgnd 246u", "Cc vbus bgnd 8u Rser=5m",
          "Rleak bgnd 0 100Meg", "Rleak2 dq 0 100Meg"]
    if case in ("normal", "rev"):
        s += ["Iload vbus bgnd 60m"]
    elif case == "revc":
        s += ["Iload vbus bgnd 60m", ".ic V(vbus)=%g V(bgnd)=0 V(e2)=%g V(g)=11.5 V(dq)=0" % (vb, vb)]
    elif case == "off":
        s += ["Rload vbus bgnd 0.84", ".ic V(vbus)=%g V(bgnd)=0.07 V(e2)=%g V(g)=11.5 V(dq)=0.07" % (vb, vb)]
    s += [".options reltol=1e-3 abstol=1e-9 vntol=1e-5 cshunt=1e-15 gmin=1e-12",
          ".tran 0 3m 0 100n" if case != "off" else ".tran 0 2m 0 100n"]
    ex = []
    if case == "normal":
        ex += [".meas TRAN vbus_pk MAX V(vbus,bgnd) FROM 100u TO 3m",
               ".meas TRAN vgs_pk MAX V(g,bgnd) FROM 100u TO 3m",
               ".meas TRAN id_pk MAX Id(M7) FROM 100u TO 3m",
               ".meas TRAN t_vgs3 WHEN V(g,bgnd)=3 CROSS=1 TD=100u",
               ".meas TRAN t_vgs10 WHEN V(g,bgnd)=10 CROSS=1 TD=100u",
               ".meas TRAN e_q7 INTEG V(dq,bgnd)*(-Id(M7)) FROM 100u TO 3m",
               ".meas TRAN i_tvs MAX I(D1) FROM 100u TO 3m", ".meas TRAN vgs_end FIND V(g,bgnd) AT=2.9m", ".meas TRAN vbus_end FIND V(vbus,bgnd) AT=2.9m"]
    elif case == "rev":
        ex += [".meas TRAN vgs_max MAX V(g,bgnd) FROM 100u TO 3m", ".meas TRAN vgs_min MIN V(g,bgnd) FROM 100u TO 3m",
               ".meas TRAN vds_max MAX V(dq,bgnd) FROM 100u TO 3m", ".meas TRAN vgnd_max MAX V(bgnd,vbus) FROM 100u TO 3m",
               ".meas TRAN vgnd_min MIN V(bgnd,vbus) FROM 100u TO 3m", ".meas TRAN id_pk MAX abs(Id(M7)) FROM 100u TO 3m", ".meas TRAN id_tvs MAX abs(I(D1)) FROM 100u TO 3m"]
    elif case == "revc":
        ex += [".meas TRAN id_pk MAX abs(Id(M7)) FROM 100u TO 3m", ".meas TRAN i_tvs MAX abs(I(D1)) FROM 100u TO 3m",
               ".meas TRAN vgs_max MAX V(g,bgnd) FROM 100u TO 3m", ".meas TRAN vcap_min MIN V(vbus,bgnd) FROM 100u TO 3m",
               ".meas TRAN e_tvs INTEG V(bgnd,vbus)*I(D1) FROM 100u TO 3m", ".meas TRAN e_q7 INTEG V(dq,bgnd)*(-Id(M7)) FROM 100u TO 3m",
               ".meas TRAN t_off WHEN V(g,bgnd)=2 FALL=1 TD=100u"]
    elif case == "off":
        ex += [".meas TRAN vbus_pk MAX V(vbus,bgnd) FROM 100u TO 3m", ".meas TRAN vgs_min MIN V(g,bgnd) FROM 100u TO 3m",
               ".meas TRAN vgs_max MAX V(g,bgnd) FROM 100u TO 3m", ".meas TRAN vdq_pk MAX V(dq,bgnd) FROM 100u TO 3m", ".meas TRAN vdq_min MIN V(dq,bgnd) FROM 100u TO 3m"]
    s += ex + [".end"]
    return "\n".join(s) + "\n"


if __name__ == "__main__":
    jobs = []
    for case, kw in (("normal", dict()), ("normal", dict(lp=2e-6, rb=10e-3)), ("normal", dict(lp=0.3e-6, rb=10e-3, lm=0.2e-6)), ("normal", dict(vb=12.6)),
                     ("rev", dict()), ("revc", dict()), ("off", dict(lp=1e-6))):
        tag = case + "_" + "_".join("%s%g" % kv for kv in kw.items())
        m, t = run(tag, netlist(case, **kw))
        print(tag, {k: round(v, 5) for k, v in m.items() if k not in ("tnom", "temp")}, flush=True)
        if not m:
            print(t[-600:])
