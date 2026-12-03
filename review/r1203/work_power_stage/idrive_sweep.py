"""IDRIVE(75k=60/120mA vs 18k=30/60mA) と ゲート抵抗4.7Ω(実装値)・ソースL 0.57/1.0nH で SHx/GHx-SHx/GLx/SPx/損失 を比較。
sim/loopL の netlist をそのまま使い、置換だけ足す。出力は work_power_stage/run に出す(既存ファイルは変更しない)。
python idrive_sweep.py
"""
import json, os, re, sys
from concurrent.futures import ThreadPoolExecutor
P_ = r"C:\Users\naota\Documents\hard pancakes motor driver\固いパンケーキ\sim\loopL"
W_ = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, P_)
import spx_extracted as S1, spx_extracted2 as S2
S1.OUT = os.path.join(W_, "run"); os.makedirs(S1.OUT, exist_ok=True)
LD = {ph: json.load(open(os.path.join(P_, "L2_%s_0.5.json" % ph), encoding="utf-8")) for ph in "ABC"}


def one(args):
    cfg, ph, t, il, d = args
    name, isrc, isnk, ls, ld, lg, rx = cfg
    net = S2.netlist(ph, LD[ph], il, t, d)
    net = re.sub(r"(?m)^(L(?:hs|ls) \S+ \S+) 0\.3n", r"\g<1> %gn" % ls, net)
    net = re.sub(r"(?m)^(L(?:hd|ld) \S+ \S+) 0\.3n", r"\g<1> %gn" % ld, net)
    net = re.sub(r"(?m)^(Lg[12] \S+ \S+) 1n", r"\g<1> %gn" % lg, net)
    net = re.sub(r"(?m)^(Rg[12] \S+ \S+) 1\.2$", r"\g<1> %g" % (1.2 + rx), net)
    net = net.replace("limit(4*(V(ch)*10.5-V(gh0,", "limit(4*(V(ch)*10.5-V(gh0,")
    net = net.replace("-(120m+V(cl)*2), 60m)", "-(%s+V(cl)*2), %s)" % (isnk, isrc))
    net = net.replace("-(120m+V(ch)*2), 60m)", "-(%s+V(ch)*2), %s)" % (isnk, isrc))
    ex = ["Dgh t_U2_SH gh0 DBODY", ".model DBODY D(Is=1e-12 Rs=1 N=1)",
          ".meas TRAN ghs_min MIN V(gh0,t_U2_SH) FROM 1u TO 12u",
          ".meas TRAN glb MAX V(gli,sli) FROM 3u TO 4.5u",
          ".meas TRAN ghb MAX V(ghi,shi) FROM 9u TO 10.5u",
          ".meas TRAN pl INTEG (Id(M1)*V(dhi,shi)+Id(M2)*V(dli,sli)) FROM 1u TO 12u"]
    net = net.replace(".end\n", "\n".join(ex) + "\n.end\n")
    m = S1.run("id_%s_%s_%d_%d_%d" % (name, ph, t, il, d), net)
    return cfg, ph, t, il, d, m


CFGS = [("75k_4.7_0.57", "60m", "120m", .57, .13, 1.37, 4.7),
        ("18k_4.7_0.57", "30m", "60m", .57, .13, 1.37, 4.7),
        ("75k_4.7_1.0", "60m", "120m", 1.0, .005, 1.84, 4.7),
        ("18k_4.7_1.0", "30m", "60m", 1.0, .005, 1.84, 4.7)]
if __name__ == "__main__":
    jobs = [(c, ph, t, il, d) for c in CFGS for il in (40, 50) for ph in "ABC" for t in (25, 125) for d in (1, -1)]
    with ThreadPoolExecutor(4) as ex:
        res = list(ex.map(one, jobs))
    agg = {}
    for cfg, ph, t, il, d, m in res:
        w = agg.setdefault((cfg[0], il), {})
        for k in ("sh_min", "ghs_min", "gl_min", "sp_min"):
            w[k] = min(w.get(k, 99), m.get(k, 99))
        for k in ("glb", "ghb"):
            w[k + str(t)] = max(w.get(k + str(t), -99), m.get(k, -99))
        if t == 125:
            w["E"] = max(w.get("E", 0), m.get("pl", 0) * 1e6)
    print("cfg il | SHx最小 GHx-SHx最小 GLx最小 SPx最小 | 低側ゲート浮き25/125 高側ゲート浮き25/125 | 1周期損失uJ(125C最悪相)")
    for (c, il), w in sorted(agg.items(), key=lambda x: (x[0][1], x[0][0])):
        print("%-14s %dA | %6.2f %6.2f %6.2f %6.2f | %.2f/%.2f %.2f/%.2f | %.1f" % (c, il, w["sh_min"], w["ghs_min"], w["gl_min"], w["sp_min"], w["glb25"], w["glb125"], w["ghb25"], w["ghb125"], w["E"]))
