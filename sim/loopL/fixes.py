"""SHx・GHx−SHx の対策候補を、ドライバ内部の GH−SH ダイオード入り・FET パッケージ 4955N 相当（ソース1.0nH）・40A で比べる（2026-12-02）。
使い方: python sim/loopL/fixes.py"""
import json, os, re, sys
P_ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, P_)
import spx_extracted as S1, spx_extracted2 as S2
S1.OUT = os.path.join(P_, "run")
IL = int(sys.argv[1]) if len(sys.argv) > 1 else 40
def base(ph, Ld, t, d):
    net = S2.netlist(ph, Ld, IL, t, d)
    net = re.sub(r"(?m)^(L(?:hs|ls) \S+ \S+) 0\.3n", r"\g<1> 1n", net)
    net = re.sub(r"(?m)^(L(?:hd|ld) \S+ \S+) 0\.3n", r"\g<1> 0.005n", net)
    net = re.sub(r"(?m)^(Lg[12] \S+ \S+) 1n", r"\g<1> 1.84n", net)
    return net
FIX = {
    "なし": [],
    "SH-GND SBD(U2の足)": ["Dx1 t_U2_GND t_U2_SH RB160M30"],
    "GH-SH SBD(U2の足)": ["Dx1 t_U2_SH gh0 RB160M30"],
    "GH-SH SBD(FETの足)": ["Dx1 {S} {G} RB160M30"],
    "スナバC 2n→4.7n": "SNUB",
}
for name, fx in FIX.items():
    w = {}
    for ph in "ABC":
        Ld = json.load(open(os.path.join(P_, "L2_%s_0.5.json" % ph), encoding="utf-8"))
        hs = S2.PH[ph]["hs"]
        for t in (25, 125):
            for d in (1, -1):
                net = base(ph, Ld, t, d)
                ex = ["Dgh t_U2_SH gh0 DBODY", ".model DBODY D(Is=1e-12 Rs=1 N=1)",
                      ".meas TRAN ghs_min MIN V(gh0,t_U2_SH) FROM 1u TO 12u", ".meas TRAN idgh MAX I(Dgh) FROM 1u TO 12u"]
                if fx == "SNUB":
                    net = re.sub(r"(?m)^(Csn[12] \S+ \S+) 2\.0n", r"\g<1> 4.7n", net)
                else:
                    ex += [l.replace("{S}", "t_%s_S" % hs).replace("{G}", "t_%s_G" % hs) for l in fx]
                net = net.replace(".end\n", "\n".join(ex) + "\n.end\n")
                m = S1.run("fix_%d_%d_%s_%d_%d" % (IL, list(FIX).index(name), ph, t, d), net)
                for k in ("sh_min", "ghs_min", "sp_min", "gl_min"):
                    w[(ph, k)] = min(w.get((ph, k), 9), m.get(k, 9))
                w[(ph, "vds")] = max(w.get((ph, "vds"), 0), m.get("vdsl_pk", 0), m.get("vdsh_pk", 0))
    print("%dA %-20s " % (IL, name) + " | ".join("%s SH %.2f GHS %.2f SP %.2f GL %.2f VDS %.1f" % (ph, w[(ph, "sh_min")], w[(ph, "ghs_min")], w[(ph, "sp_min")], w[(ph, "gl_min")], w[(ph, "vds")]) for ph in "ABC"), flush=True)
