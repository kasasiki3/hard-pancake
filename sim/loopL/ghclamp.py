"""GHx−SHx にドライバ内部のダイオード（SH→GH）を入れて、SHx・GHx−SHx 等を回し直す（2026-12-02）。電流源のドライバ近似では GH が SH より −10〜−22V まで浮くため。使い方: python sim/loopL/ghclamp.py"""
import json, os, re, sys
P_ = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\sim\loopL"
sys.path.insert(0, P_)
import spx_extracted as S1, spx_extracted2 as S2
S1.OUT = os.path.join(P_, "run")
for il in (40, 50):
 for tag, ls, ld, lg in (("0.3nH", .3, .3, 1.0), ("4H02NF", .57, .13, 1.37), ("4955N", 1.0, .005, 1.84)):
  for ph in "ABC":
    Ld = json.load(open(os.path.join(P_, "L2_%s_0.5.json" % ph), encoding="utf-8"))
    w = {}
    for t in (25, 125):
        for d in (1, -1):
            net = S2.netlist(ph, Ld, il, t, d)
            net = re.sub(r"(?m)^(L(?:hs|ls) \S+ \S+) 0\.3n", r"\g<1> %gn" % ls, net)
            net = re.sub(r"(?m)^(L(?:hd|ld) \S+ \S+) 0\.3n", r"\g<1> %gn" % ld, net)
            net = re.sub(r"(?m)^(Lg[12] \S+ \S+) 1n", r"\g<1> %gn" % lg, net)
            ex = ["Dgh t_U2_SH gh0 DBODY", ".model DBODY D(Is=1e-12 Rs=1 N=1)",
                  ".meas TRAN ghs_min MIN V(gh0,t_U2_SH) FROM 1u TO 12u", ".meas TRAN idgh MAX I(Dgh) FROM 1u TO 12u",
                  ".meas TRAN qdgh INTEG I(Dgh) FROM 1u TO 12u"]
            net = net.replace(".end\n", "\n".join(ex) + "\n.end\n")
            m = S1.run("ghc_%s_%s_%d_%d_%d" % (tag, ph, il, t, d), net)
            for k in ("ghs_min", "sh_min", "sp_min", "gl_min"):
                w[k] = min(w.get(k, 9), m.get(k, 9))
            w["idgh"] = max(w.get("idgh", 0), m.get("idgh", 0))
    print("%dA %-6s %s GHclamp " % (il, tag, ph) + " ".join("%s=%.2f" % kv for kv in w.items()), flush=True)
