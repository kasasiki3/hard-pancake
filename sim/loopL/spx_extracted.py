"""抽出した銅箔のインダクタンス行列（sim/loopL/L_<相>_<格子>.json）でSPx・GLx・VDSを回し、従来の見積もり（寄生1倍・2倍）と並べる（2026-12-01）。
回路の残り（FETのモデル、ゲートドライバの近似、スナバ・C45の値、ゲート線・PGNDの寄生）は sim/spx_temp_current.py（査読r1130のCarbonの回路）と同じ。
銅箔の部分は、ネットごとに基準の端子から各端子へのインダクタを星形に置き、全部の組をKで結合する（端子インダクタンス行列そのもの）。
使い方: python sim/loopL/spx_extracted.py [格子mm]"""
import json, os, re, subprocess, sys
import numpy as np
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, ".."))
ROOT = os.path.join(HERE, "..", "..")
LT = os.path.expandvars(r"%LOCALAPPDATA%\Programs\ADI\LTspice\LTspice.exe")
OUT = os.path.join(HERE, "run"); os.makedirs(OUT, exist_ok=True)

PH = {"A": dict(hs="Q1", ls="Q2", c45=("C45", "C60"), sh="R11", cin=("C20", "C19"), el=("C1",), snh=("R31", "C51"), snl=("R32", "C52"), ntp="NT1", ntn="NT2", mot="J2", bat=True),
      "B": dict(hs="Q3", ls="Q4", c45=("C46", "C61"), sh="R13", cin=("C23", "C22"), el=("C1", "C2"), snh=("R33", "C53"), snl=("R34", "C54"), ntp="NT3", ntn="NT4", mot="J3", bat=False),
      "C": dict(hs="Q5", ls="Q6", c45=("C47", "C62"), sh="R15", cin=("C26", "C25"), el=("C2", "C3"), snh=("R35", "C55"), snl=("R36", "C56"), ntp="NT5", ntn="NT6", mot="J4", bat=False)}


def fet(t):
    # sim/spx_temp_current.py の model(t) と同じ（Carbon の 25℃ 図7 と 125℃ の直線内挿）
    a = (t - 25) / 100
    L = lambda x, y: x + (y - x) * a
    return (".model FET VDMOS(Rg=0 Vto=%.3f Kp=%.1f Rd=%.3fm Rs=%.3fm Rb=%.3fm Cgdmax=0.35n Cgdmin=0.028n A=0.6 Cgs=3.55n Cjo=4.5n "
            "M=0.42 VJ=0.8 Is=%.3g TT=%.2fn BV=%.1f Ibv=1m Rds=10Meg)" % (L(1.6, .7), L(121, 90), L(1.4, 2.17), L(.4, .62), L(1.5, 1.8),
                                                                         1e-12 * 10 ** (4 * a), L(15, 22), L(66, 68)))


def node(name, refs):
    return {refs["VBUS"]: "dh", refs["GND"]: "0"}.get(name, "t_" + re.sub(r"\W", "_", name))


def netlist(ph, Ld, il, t, ldir):
    P = PH[ph]
    names, L, refs = Ld["names"], np.array(Ld["L_nH"]), Ld["refs"]
    nets = Ld["net"]
    rn = {net: ("dh" if net == "VBUS" else "0" if net == "GND" else node(r, refs)) for net, r in refs.items()}
    rn[[k for k in refs if k not in ("VBUS", "GND") and refs[k] == P["ls"] + ".D"][0]] = "dl"
    rn[[k for k in refs if refs[k] == P["ntp"] + ".2"][0]] = "spobs"
    N = lambda k: rn[nets[k]] if False else node(k, refs)
    s = ["* half bridge %s with extracted copper inductance (pitch %g mm)" % (ph, Ld["pitch"]), ".param VB=25.2 IL=%g" % il]
    # 銅箔（星形＋結合）
    for i, k in enumerate(names):
        s.append("Lx%d %s %s %.5fn Rpar=100" % (i, N(k), rn[nets[k]], L[i, i]))
    for i in range(len(names)):
        for j in range(i + 1, len(names)):
            c = L[i, j] / np.sqrt(L[i, i] * L[j, j])
            if abs(c) > 1e-4:
                s.append("K%d_%d Lx%d Lx%d %.5f" % (i, j, i, j, c))
    q = lambda k: N(k)
    hs, ls = P["hs"], P["ls"]
    c45, c60 = P["c45"]
    s += ["* FET（パッケージ 0.3nH×端子）",
          "Lhd dh dhi 0.3n Rpar=100", "M1 dhi ghi shi shi FET", "Lhs shi %s 0.3n Rpar=100" % q(hs + ".S"),
          "Lld dl dli 0.3n Rpar=100", "M2 dli gli sli sli FET", "Lls sli %s 0.3n Rpar=100" % q(ls + ".S"),
          "* VBUS–SP 1µF×2（DCバイアスで合計1.2µF、Carbonと同じ）",
          "R45 %s n45 5m" % q(c45 + ".a"), "C45 n45 %s 0.6u" % q(c45 + ".b"),
          "R60 %s n60 5m" % q(c60 + ".a"), "C60 n60 %s 0.6u" % q(c60 + ".b"),
          "* シャント 0.5mΩ", "Rsh %s %s 0.5m" % (q(P["sh"] + ".a"), q(P["sh"] + ".b")),
          "* VBUS–GND 2.2µF（実効1.5µF）と100nF（実効0.09µF）",
          "Rc1 %s c2 4m" % q(P["cin"][0] + ".a"), "Cc1 c2 %s 1.5u" % q(P["cin"][0] + ".b"),
          "Rc3 %s c4 15m" % q(P["cin"][1] + ".a"), "Cc2 c4 %s 0.09u" % q(P["cin"][1] + ".b"),
          "* スナバ 2.2Ω＋2.2nF（Carbonと同じ2.0n）",
          "Rsn1 %s %s 2.2" % (q(P["snh"][0] + ".a"), q(P["snh"][0] + ".b")), "Csn1 %s %s 2.0n" % (q(P["snh"][1] + ".a"), q(P["snh"][1] + ".b")),
          "Rsn2 %s %s 2.2" % (q(P["snl"][0] + ".a"), q(P["snl"][0] + ".b")), "Csn2 %s %s 2.0n" % (q(P["snl"][1] + ".a"), q(P["snl"][1] + ".b"))]
    # 電解（ESL 8nH・30mΩ・100µF、窓の中の分）と、窓の外の電解・電源（従来どおり）
    for k, c in enumerate(P["el"]):
        s += ["Lel%d %s e%da 6n Rpar=100" % (k, q(c + ".1"), k), "Rel%d e%da e%db 30m" % (k, k, k), "Cel%d e%db %s 100u" % (k, k, q(c + ".2"))]
    s += ["Lk2 dh k3 10n Rpar=100", "Rk2 k3 k4 15m", "Ck2 k4 0 %du" % (200 if len(P["el"]) == 1 else 100)]
    if P["bat"]:
        s += ["Vb bat bn {VB}", "Rb bat b1 10m", "Lb b1 %s 1u Rpar=100" % q("J1.1"), "Rq7 bn %s 2.4m" % q("Q7.S")]
    else:
        s += ["Vb bat 0 {VB}", "Rb bat b1 10m", "Lb b1 dh 1u Rpar=100"]
    sw = q(hs + ".S")
    s += ["* ゲート（Carbonと同じ。高側の基準は高側FETのソースのパッド）",
          "Lgh gh0 gha 30n Rpar=100", "Rgh gha ghi 1.2",
          "Bgh %s gh0 I=limit(4*(V(ch)*10.5-V(gh0,%s)), -(120m+V(cl)*2), 60m)" % (sw, sw),
          "Lpg pg t_DRVGND 0.5n Rpar=100",   # DRVのPGNDピン・ビア（板の中のGNDの経路は抽出した行列に含む）
          "Bgl pg gl00 I=limit(4*(V(cl)*10.5-V(gl00,pg)), -(120m+V(ch)*2), 60m)",
          "Lgl1 gl00 gld 7n Rpar=100", "Lcl pg dcla 1.2n Rpar=50", "Dcl dcla gld RB160M30", "Lgl2 gld gla 25n Rpar=100", "Rgl gla gli 1.2",
          "Vch ch 0 PULSE(0 1 3u 5n 5n 4u 100u)", "Vcl cl 0 PULSE(1 0 1.5u 5n 5n 7.5u 100u)",
          "Iload %s" % ("%s 0 {IL}" % q(P["mot"] + ".1") if ldir > 0 else "0 %s {IL}" % q(P["mot"] + ".1")),
          "Cp dl 0 100p", fet(t),
          ".model RB160M30 D(Is=8u Rs=0.065 N=1.08 Cjo=65p M=0.4 Vj=0.5 Bv=35)",
          ".options reltol=1e-3 abstol=1e-6 vntol=1e-4 cshunt=1e-15",
          ".tran 0 12u 0 0.2n",
          ".meas TRAN sp_min MIN V(spobs,t_DRVGND) FROM 1u TO 12u", ".meas TRAN sp_kel MIN V(spobs) FROM 1u TO 12u", ".meas TRAN sn_min MIN -V(t_DRVGND) FROM 1u TO 12u", ".meas TRAN sn_max MAX -V(t_DRVGND) FROM 1u TO 12u", ".meas TRAN sp_max MAX V(spobs,t_DRVGND) FROM 1u TO 12u",
          ".meas TRAN spfet_min MIN V(%s,t_DRVGND) FROM 1u TO 12u" % q(ls + ".S"),
          ".meas TRAN t_sp_lt3v_ns INTEG (if(V(spobs,t_DRVGND)<-3.0, 1e9, 0)) FROM 1u TO 12u",
          ".meas TRAN gl_min MIN V(gl00,pg) FROM 1u TO 12u",
          ".meas TRAN vdsl_pk MAX V(dli,sli) FROM 1u TO 12u",
          ".meas TRAN vdsh_pk MAX V(dhi,shi) FROM 1u TO 12u",
          ".meas TRAN sw_min MIN V(%s,t_DRVGND) FROM 1u TO 12u" % sw, ".end"]
    return "\n".join(s) + "\n"


def run(tag, text):
    f = os.path.join(OUT, tag + ".cir")
    open(f, "w", encoding="utf-8").write(text)
    subprocess.run([LT, "-b", f], timeout=600, creationflags=0x08000000)
    t = open(f[:-4] + ".log", "rb").read(); t = t.decode("utf-16-le" if b"\0" in t[:40] else "utf-8", "ignore")
    m = {a.lower(): float(b) for a, b in re.findall(r"(?im)^(\w+):.*?=\s*([-\d.e+]+)", t)}
    if "sp_min" not in m:
        print("  失敗:", tag, t[-400:])
    return m


if __name__ == "__main__":
    pitch = sys.argv[1] if len(sys.argv) > 1 else "0.5"
    print("相 温度 電流 向き | SPx   SPx最大 SNx範囲      SP-SNケルビン SPx(FET) <-3V | GLx    | VDSL VDSH | SHx")
    for ph in "ABC":
        fn = os.path.join(HERE, "L_%s_%s.json" % (ph, pitch))
        if not os.path.exists(fn):
            continue
        Ld = json.load(open(fn, encoding="utf-8"))
        for t, il in ((25, 50), (80, 30), (80, 50), (125, 50)):
            for d in (1, -1):
                m = run("X_%s_%s_%d_%d_%s" % (ph, pitch, t, il, "out" if d > 0 else "in"), netlist(ph, Ld, il, t, d))
                print("%s %4d %4d %-3s | %6.2f %5.2f %5.2f〜%5.2f %6.2f %6.2f %5.1fns | %6.2f | %5.1f %5.1f | %6.2f" % (
                    ph, t, il, "out" if d > 0 else "in", m.get("sp_min", np.nan), m.get("sp_max", np.nan), m.get("sn_min", np.nan), m.get("sn_max", np.nan),
                    m.get("sp_kel", np.nan), m.get("spfet_min", np.nan), m.get("t_sp_lt3v_ns", np.nan),
                    m.get("gl_min", np.nan), m.get("vdsl_pk", np.nan), m.get("vdsh_pk", np.nan), m.get("sw_min", np.nan)), flush=True)
