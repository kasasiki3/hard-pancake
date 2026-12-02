"""FETのパッケージの寄生（ソース・ドレイン・ゲート）を、0.3/0.3/1nH（従来の仮定）・NTMFS4H02NF・NTMFS4955N の値に変えて SPx・SNx・GLx・SHx・VDS を回す（2026-12-02）。使い方: python sim/loopL/pkg.py"""
import json, os, re, sys
P_ = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\sim\loopL"
sys.path.insert(0, P_)
import spx_extracted as S1, spx_extracted2 as S2
S1.OUT = os.path.join(P_, "run")
COND = [(t, i, d) for t, i in ((25, 50), (80, 30), (80, 50), (125, 50)) for d in (1, -1)]
for tag, ls, ld, lg in (("now", .3, .3, 1.0), ("4H02NF", .57, .13, 1.37), ("4955N", 1.0, .005, 1.84)):
    for ph in "ABC":
        Ld = json.load(open(os.path.join(P_, "L2_%s_0.5.json" % ph), encoding="utf-8"))
        w = {}
        for t, il, d in COND:
            net = S2.netlist(ph, Ld, il, t, d)
            net = re.sub(r"(?m)^(L(?:hs|ls) \S+ \S+) 0\.3n", r"\g<1> %gn" % ls, net)
            net = re.sub(r"(?m)^(L(?:hd|ld) \S+ \S+) 0\.3n", r"\g<1> %gn" % ld, net)
            net = re.sub(r"(?m)^(Lg[12] \S+ \S+) 1n", r"\g<1> %gn" % lg, net)
            m = S1.run("pkg_%s_%s_%d_%d_%d" % (tag, ph, t, il, d), net)
            for k in ("sp_min", "sn_min", "gl_min", "sh_min"):
                w[k] = min(w.get(k, 9), m.get(k, 9))
            w["vds"] = max(w.get("vds", 0), m.get("vdsl_pk", 0), m.get("vdsh_pk", 0))
        print("%-7s %s SP %.2f SN %.2f GL %.2f SH %.2f VDS %.1f" % (tag, ph, w["sp_min"], w["sn_min"], w["gl_min"], w["sh_min"], w["vds"]), flush=True)
