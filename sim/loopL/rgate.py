"""外付けゲート抵抗（上下とも、FETのゲートの手前に直列）の効果を、ドライバ内部の GH−SH ダイオード入りのモデルで見る（2026-12-02）。
使い方: python sim/loopL/rgate.py"""
import json, os, re, sys
P_ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, P_)
import spx_extracted as S1, spx_extracted2 as S2
S1.OUT = os.path.join(P_, "run")
PK = {"0.57nH": (.57, .13, 1.37), "1.0nH": (1.0, .005, 1.84)}
for il in (40, 50):
  for pk, (ls, ld, lg) in PK.items():
    for rx in (0, 2.2, 3.3, 4.7):
        w = {}
        for ph in "ABC":
            Ld = json.load(open(os.path.join(P_, "L2_%s_0.5.json" % ph), encoding="utf-8"))
            for t in (25, 125):
                for d in (1, -1):
                    net = S2.netlist(ph, Ld, il, t, d)
                    net = re.sub(r"(?m)^(L(?:hs|ls) \S+ \S+) 0\.3n", r"\g<1> %gn" % ls, net)
                    net = re.sub(r"(?m)^(L(?:hd|ld) \S+ \S+) 0\.3n", r"\g<1> %gn" % ld, net)
                    net = re.sub(r"(?m)^(Lg[12] \S+ \S+) 1n", r"\g<1> %gn" % lg, net)
                    net = re.sub(r"(?m)^(Rg[12] \S+ \S+) 1\.2$", r"\g<1> %g" % (1.2 + rx), net)
                    ex = ["Dgh t_U2_SH gh0 DBODY", ".model DBODY D(Is=1e-12 Rs=1 N=1)",
                          ".meas TRAN ghs_min MIN V(gh0,t_U2_SH) FROM 1u TO 12u",
                          ".meas TRAN pl INTEG (Id(M1)*V(dhi,shi)+Id(M2)*V(dli,sli)) FROM 1u TO 12u"]
                    net = net.replace(".end\n", "\n".join(ex) + "\n.end\n")
                    m = S1.run("rg_%d_%s_%g_%s_%d_%d" % (il, pk[:-2], rx, ph, t, d), net)
                    for k in ("sh_min", "ghs_min", "sp_min", "gl_min"):
                        w[(ph, k)] = min(w.get((ph, k), 9), m.get(k, 9))
                    w[(ph, "vds")] = max(w.get((ph, "vds"), 0), m.get("vdsl_pk", 0), m.get("vdsh_pk", 0))
                    if t == 125:
                        w[(ph, "E")] = max(w.get((ph, "E"), 0), m.get("pl", 0) * 1e6)
        print("%dA %-6s Rg+%-3g " % (il, pk, rx) + " | ".join("%s SH %.2f GHS %.2f SP %.2f GL %.2f VDS %.1f E %.1fuJ" % (ph, w[(ph, "sh_min")], w[(ph, "ghs_min")], w[(ph, "sp_min")], w[(ph, "gl_min")], w[(ph, "vds")], w[(ph, "E")]) for ph in "ABC"), flush=True)
