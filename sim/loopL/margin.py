"""電流ごとの余裕（ドライバ内部の GH−SH ダイオード入り、FETパッケージ 0.3／0.57／1.0nH）。使い方: python sim/loopL/margin.py 20 30"""
import json, os, re, sys
P_ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, P_)
import spx_extracted as S1, spx_extracted2 as S2
S1.OUT = os.path.join(P_, "run")
for il in map(int, sys.argv[1:]):
    for tag, ls, ld, lg in (("0.3nH", .3, .3, 1.0), ("0.57nH", .57, .13, 1.37), ("1.0nH", 1.0, .005, 1.84)):
        w = {}
        for ph in "ABC":
            Ld = json.load(open(os.path.join(P_, "L2_%s_0.5.json" % ph), encoding="utf-8"))
            for t in (25, 125):
                for d in (1, -1):
                    net = S2.netlist(ph, Ld, il, t, d)
                    net = re.sub(r"(?m)^(L(?:hs|ls) \S+ \S+) 0\.3n", r"\g<1> %gn" % ls, net)
                    net = re.sub(r"(?m)^(L(?:hd|ld) \S+ \S+) 0\.3n", r"\g<1> %gn" % ld, net)
                    net = re.sub(r"(?m)^(Lg[12] \S+ \S+) 1n", r"\g<1> %gn" % lg, net)
                    ex = ["Dgh t_U2_SH gh0 DBODY", ".model DBODY D(Is=1e-12 Rs=1 N=1)", ".meas TRAN ghs_min MIN V(gh0,t_U2_SH) FROM 1u TO 12u"]
                    net = net.replace(".end\n", "\n".join(ex) + "\n.end\n")
                    m = S1.run("mg_%d_%s_%s_%d_%d" % (il, tag, ph, t, d), net)
                    for k in ("sp_min", "sn_min", "gl_min", "sh_min", "ghs_min"):
                        w[k] = min(w.get(k, 9), m.get(k, 9))
                    for k in ("sp_max", "sn_max"):
                        w[k] = max(w.get(k, -9), m.get(k, -9))
                    w["vds"] = max(w.get("vds", 0), m.get("vdsl_pk", 0), m.get("vdsh_pk", 0))
        print("%dA %-6s SPx %.2f/%+.2f SNx %.2f/%+.2f GLx %.2f SHx %.2f GHx-SHx %.2f VDS %.1f" % (il, tag, w["sp_min"], w["sp_max"], w["sn_min"], w["sn_max"], w["gl_min"], w["sh_min"], w["ghs_min"], w["vds"]), flush=True)
