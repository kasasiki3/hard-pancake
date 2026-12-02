"""extract2.py の行列（sim/loopL/L2_<相>_<格子>.json）でSPx・SNx・GLx・SHx・VDSを回す（2026-12-01）。
電力ループ・ゲート線・検出線・DRVの下までのGNDは全部抽出した値。SPx等は DRV（U2）のピンの電圧を U2 のGNDピン基準で測る（データシートの絶対最大の定義）。
FETのモデル・ゲートドライバの近似・スナバ・C45の値は sim/spx_temp_current.py（Carbonの回路）と同じ。FETのパッケージは各端子0.3nH、ゲートは1nH＋1.2Ω。
使い方: python sim/loopL/spx_extracted2.py [格子mm] [相...]"""
import json, os, re, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from spx_extracted import fet, run
from extract2 import PH


def netlist(ph, Ld, il, t, ldir, scale=1.0):
    P = PH[ph]
    names, L, ref = Ld["names"], np.array(Ld["L_nH"]), Ld["ref"]
    hs, ls = P["hs"], P["ls"]
    SPC = {hs + ".D": "dh", P["ntn"]: "0", ls + ".D": "dl", P["ntp"]: "spobs", "U2.GH": "gh0", "U2.GL": "gl00"}
    q = lambda k: SPC.get(k, "t_" + re.sub(r"\W", "_", k))
    s = ["* half bridge %s, extracted copper incl. gate/sense traces (pitch %g mm)" % (ph, Ld["pitch"]), ".param VB=25.2 IL=%g" % il]
    for i, k in enumerate(names):
        s.append("Lx%d %s %s %.5fn Rpar=100" % (i, q(k), q(ref[k]), L[i, i] * scale))
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            c = L[i, j] / np.sqrt(L[i, i] * L[j, j])
            if abs(c) > 1e-4:
                s.append("K%d_%d Lx%d Lx%d %.5f" % (i, j, i, j, c))
    c45, c60 = P["c45"]
    s += ["Lhd dh dhi 0.3n Rpar=100", "M1 dhi ghi shi shi FET", "Lhs shi %s 0.3n Rpar=100" % q(hs + ".S"),
          "Lld dl dli 0.3n Rpar=100", "M2 dli gli sli sli FET", "Lls sli %s 0.3n Rpar=100" % q(ls + ".S"),
          "Lg1 %s g1 1n Rpar=100" % q(hs + ".G"), "Rg1 g1 ghi 1.2", "Lg2 %s g2 1n Rpar=100" % q(ls + ".G"), "Rg2 g2 gli 1.2",
          "R45 %s n45 5m" % q(c45 + ".a"), "C45 n45 %s 0.6u" % q(c45 + ".b"),
          "R60 %s n60 5m" % q(c60 + ".a"), "C60 n60 %s 0.6u" % q(c60 + ".b"),
          "Rsh %s %s 0.5m" % (q(P["sh"] + ".a"), q(P["sh"] + ".b")),
          "Rc1 %s c2 4m" % q(P["cin"][0] + ".a"), "Cc1 c2 %s 1.5u" % q(P["cin"][0] + ".b"),
          "Rc3 %s c4 15m" % q(P["cin"][1] + ".a"), "Cc2 c4 %s 0.09u" % q(P["cin"][1] + ".b"),
          "Rsn1 %s %s 2.2" % (q(P["snh"][0] + ".a"), q(P["snh"][0] + ".b")), "Csn1 %s %s 2.0n" % (q(P["snh"][1] + ".a"), q(P["snh"][1] + ".b")),
          "Rsn2 %s %s 2.2" % (q(P["snl"][0] + ".a"), q(P["snl"][0] + ".b")), "Csn2 %s %s 2.0n" % (q(P["snl"][1] + ".a"), q(P["snl"][1] + ".b"))]
    for k, c in enumerate(P["el"]):
        s += ["Lel%d %s e%da 6n Rpar=100" % (k, q(c + ".1"), k), "Rel%d e%da e%db 22m" % (k, k, k), "Cel%d e%db %s 82u" % (k, k, q(c + ".2"))]   # HHXF630ARA820MJA0G（82µF・22mΩ）
    s += ["Lk2 dh k3 10n Rpar=100", "Rk2 k3 k4 11m", "Ck2 k4 0 %du" % (164 if len(P["el"]) == 1 else 82)]
    if P["bat"]:
        s += ["Vb bat bn {VB}", "Rb bat b1 10m", "Lb b1 %s 1u Rpar=100" % q("J1.1"), "Rq7 bn %s 2.4m" % q("Q7.S")]
    else:
        s += ["Vb bat 0 {VB}", "Rb bat b1 10m", "Lb b1 dh 1u Rpar=100"]
    sh, pg = q("U2.SH"), q("U2.GND")
    s += ["Bgh %s gh0 I=limit(4*(V(ch)*10.5-V(gh0,%s)), -(120m+V(cl)*2), 60m)" % (sh, sh),
          "Bgl %s gl00 I=limit(4*(V(cl)*10.5-V(gl00,%s)), -(120m+V(ch)*2), 60m)" % (pg, pg),
          "Dcl %s %s RB160M30" % (q(P["dcl"] + ".A"), q(P["dcl"] + ".K")),
          "Vch ch 0 PULSE(0 1 3u 5n 5n 4u 100u)", "Vcl cl 0 PULSE(1 0 1.5u 5n 5n 7.5u 100u)",
          "Iload %s" % ("%s 0 {IL}" % q(P["mot"] + ".1") if ldir > 0 else "0 %s {IL}" % q(P["mot"] + ".1")),
          "Cp dl 0 100p", fet(t),
          ".model RB160M30 D(Is=8u Rs=0.065 N=1.08 Cjo=65p M=0.4 Vj=0.5 Bv=35)",
          ".options reltol=1e-3 abstol=1e-6 vntol=1e-4 cshunt=1e-15",
          ".tran 0 12u 0 0.2n"]
    sp, sn = q("U2.SP"), q("U2.SN")
    for nm, ex in (("sp", "V(%s,%s)" % (sp, pg)), ("sn", "V(%s,%s)" % (sn, pg)), ("gl", "V(gl00,%s)" % pg), ("sh", "V(%s,%s)" % (sh, pg)),
                   ("spsn", "V(%s,%s)" % (sp, sn))):
        s += [".meas TRAN %s_min MIN %s FROM 1u TO 12u" % (nm, ex), ".meas TRAN %s_max MAX %s FROM 1u TO 12u" % (nm, ex)]
    s += [".meas TRAN t_sp_lt3v_ns INTEG (if(V(%s,%s)<-3.0, 1e9, 0)) FROM 1u TO 12u" % (sp, pg),
          ".meas TRAN vdsl_pk MAX V(dli,sli) FROM 1u TO 12u", ".meas TRAN vdsh_pk MAX V(dhi,shi) FROM 1u TO 12u", ".end"]
    return "\n".join(s) + "\n"


if __name__ == "__main__":
    pitch = sys.argv[1] if len(sys.argv) > 1 else "0.5"
    scale = 1.0
    args = sys.argv[2:]
    if args and args[0].startswith("x"):
        scale = float(args[0][1:]); args = args[1:]   # 抽出した銅のインダクタンスを全部この倍率にする（余裕の確認）
    phs = args or list("ABC")
    print("相 温度 電流 向き | SPx 最小/最大   | SNx 最小/最大   | GLx 最小 | SHx 最小 | VDSL VDSH")
    for ph in phs:
        fn = os.path.join(HERE, "L2_%s_%s.json" % (ph, pitch))
        if not os.path.exists(fn):
            continue
        Ld = json.load(open(fn, encoding="utf-8"))
        for t, il in ((25, 50), (80, 30), (80, 50), (125, 50)):
            for d in (1, -1):
                m = run("Y_%s_%s_x%g_%d_%d_%s" % (ph, pitch, scale, t, il, "out" if d > 0 else "in"), netlist(ph, Ld, il, t, d, scale))
                g = lambda k: m.get(k, np.nan)
                print("%s %4d %4d %-3s | %6.2f %5.2f | %6.2f %5.2f | %6.2f | %6.2f | %5.1f %5.1f" % (
                    ph, t, il, "out" if d > 0 else "in", g("sp_min"), g("sp_max"), g("sn_min"), g("sn_max"), g("gl_min"), g("sh_min"),
                    g("vdsl_pk"), g("vdsh_pk")), flush=True)
