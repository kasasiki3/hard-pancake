"""最大25A運用の確認（2026-12-02）その1: スイッチングの跳ねと短絡（LTspice、基板から抽出した寄生）。
回路は sim/loopL/spx_extracted2.py（抽出した銅のL行列）＋ ghclamp.py（ドライバ内部の SH→GH ダイオード）＋ rgate.py（外付けゲート抵抗）と同じ。
(1) 25A・25/125℃・電流の向き2つ・3相で、FETのパッケージのソース 0.57nH／1.0nH、ゲート抵抗 0Ω／4.7Ω。
(2) 短絡: 高側オン中に相–GND、低側オン中に相–VBUS（短絡線のL 0.1/0.3/1µH・5mΩ）。DRV8323RH の VDS 監視のデグリッチ 4µs（H版固定）の間オンのまま、その後ドライバが切る。
使い方: python sim/r25_sw.py [sw|sc]"""
import json, os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
LP = os.path.join(HERE, "loopL")
sys.path.insert(0, LP)
import spx_extracted as S1, spx_extracted2 as S2
S1.OUT = os.path.join(HERE, "run", "r25"); os.makedirs(S1.OUT, exist_ok=True)
PK = {"0.57nH": (.57, .13, 1.37), "1.0nH": (1.0, .005, 1.84)}
L = {ph: json.load(open(os.path.join(LP, "L2_%s_0.5.json" % ph), encoding="utf-8")) for ph in "ABC"}
EX = ["Dgh t_U2_SH gh0 DBODY", ".model DBODY D(Is=1e-12 Rs=1 N=1)",
      ".meas TRAN ghs_min MIN V(gh0,t_U2_SH) FROM 1u TO 12u",
      ".meas TRAN ghs_max MAX V(gh0,t_U2_SH) FROM 1u TO 12u"]


def base(ph, il, t, d, pk, rx):
    ls, ld, lg = PK[pk]
    net = S2.netlist(ph, L[ph], il, t, d)
    net = re.sub(r"(?m)^(L(?:hs|ls) \S+ \S+) 0\.3n", r"\g<1> %gn" % ls, net)
    net = re.sub(r"(?m)^(L(?:hd|ld) \S+ \S+) 0\.3n", r"\g<1> %gn" % ld, net)
    net = re.sub(r"(?m)^(Lg[12] \S+ \S+) 1n", r"\g<1> %gn" % lg, net)
    net = re.sub(r"(?m)^(Rg[12] \S+ \S+) 1\.2$", r"\g<1> %g" % (1.2 + rx), net)
    return net


def sw():
    print("25A スイッチング（各相 25/125℃・向き2つの最悪）  定格: SHx −7V(過渡) / GHx−SHx −1.6V / SPx ±3V(過渡) / GLx −1.5V / VDS 60V")
    for pk in PK:
        for rx in (0, 4.7):
            w = {}
            for ph in "ABC":
                for t in (25, 125):
                    for d in (1, -1):
                        net = base(ph, 25, t, d, pk, rx).replace(".end\n", "\n".join(EX) + "\n.end\n")
                        m = S1.run("sw25_%s_%g_%s_%d_%d" % (pk[:-2], rx, ph, t, d), net)
                        for k in ("sh_min", "ghs_min", "sp_min", "gl_min", "sn_min"):
                            w[(ph, k)] = min(w.get((ph, k), 99), m.get(k, 99))
                        for k in ("sp_max", "sn_max", "vdsl_pk", "vdsh_pk"):
                            w[(ph, k)] = max(w.get((ph, k), -99), m.get(k, -99))
            print("pkg %-6s Rg+%-3g " % (pk, rx) + " | ".join(
                "%s SH %.2f GHS %.2f SP %.2f/%.2f SN %.2f/%.2f GL %.2f VDS %.1f/%.1f" % (
                    ph, w[(ph, "sh_min")], w[(ph, "ghs_min")], w[(ph, "sp_min")], w[(ph, "sp_max")], w[(ph, "sn_min")], w[(ph, "sn_max")],
                    w[(ph, "gl_min")], w[(ph, "vdsl_pk")], w[(ph, "vdsh_pk")]) for ph in "ABC"), flush=True)


def sc():
    print("短絡（4µsオンのまま→遮断）。IDM 900A(10µs) / VDS 60V / EAS 565mJ(9A) / DRV VM・VDRAIN 65V")
    for ph in "AB":
        mot = "t_" + S2.PH[ph]["mot"] + "_1"
        for kind in ("HS-GND", "LS-VBUS"):
            for lsc in ("0.1u", "0.3u", "1u"):
                net = base(ph, 25, 125, 1, "1.0nH", 0)
                net = re.sub(r"(?m)^Iload .*$", ("Lsc %s scx %s Rpar=100\nRsc scx 0 5m" % (mot, lsc)) if kind == "HS-GND"
                             else ("Lsc %s scx %s Rpar=100\nRsc scx dh 5m" % (mot, lsc)), net)
                if kind == "HS-GND":
                    net = re.sub(r"(?m)^Vcl .*$", "Vcl cl 0 PULSE(1 0 1.5u 5n 5n 30u 100u)", net)   # 低側は1.5µsで切ったまま
                    net = re.sub(r"(?m)^Vch .*$", "Vch ch 0 PULSE(0 1 2u 5n 5n 4u 100u)", net)
                else:
                    net = re.sub(r"(?m)^Vch .*$", "Vch ch 0 0", net)
                    net = re.sub(r"(?m)^Vcl .*$", "Vcl cl 0 PULSE(0 1 2u 5n 5n 4u 100u)", net)
                ex = EX + [".meas TRAN ih MAX Id(M1) FROM 1u TO 12u", ".meas TRAN il_ MAX Id(M2) FROM 1u TO 12u",
                           ".meas TRAN eh INTEG Id(M1)*V(dhi,shi) FROM 1u TO 12u", ".meas TRAN el INTEG Id(M2)*V(dli,sli) FROM 1u TO 12u",
                           ".meas TRAN vb_max MAX V(dh) FROM 1u TO 12u", ".meas TRAN vb_min MIN V(dh) FROM 1u TO 12u"]
                net = net.replace(".end\n", "\n".join(ex) + "\n.end\n")
                m = S1.run("sc25_%s_%s_%s" % (ph, kind, lsc), net)
                g = lambda k: m.get(k, float("nan"))
                print("%s %-7s Lsc=%-4s | Id高 %.0fA 低 %.0fA | E高 %.1fmJ 低 %.1fmJ | VDS高 %.1f 低 %.1fV | VBUS %.1f〜%.1fV | SH %.2f SP %.2f GL %.2f GHS %.2f" % (
                    ph, kind, lsc, g("ih"), g("il_"), g("eh") * 1e3, g("el") * 1e3, g("vdsh_pk"), g("vdsl_pk"), g("vb_min"), g("vb_max"),
                    g("sh_min"), g("sp_min"), g("gl_min"), g("ghs_min")), flush=True)


if __name__ == "__main__":
    what = sys.argv[1:] or ["sw", "sc"]
    if "sc" in what:
        sc()
    if "sw" in what:
        sw()
