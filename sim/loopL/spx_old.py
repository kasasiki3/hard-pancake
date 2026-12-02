"""比較用: 従来の見積もりの寄生（Carbonの回路、寄生1倍・2倍）を spx_extracted.py と同じ条件（温度・電流・向き）で回す。SPxは従来どおり V(sp)（シャントのGND端の先の接続点が基準）。"""
import os, re, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)
from spx_extracted import fet, run
src = open(os.path.join(HERE, "..", "..", "review", "r1130", "work_carbon", "ltspice_part2.py"), encoding="utf-8").read()
NET = re.search(r'SPX_NET = """(.*?)"""', src, re.S).group(1).replace(".param VB=25.2 IL=50", ".param VB=25.2 IL={il}")
P = {"1x": dict(ld="0.9n", lsw="0.2n", lsh="0.8n", lret="0.5n", l45="0.7n"), "2x": dict(ld="1.8n", lsw="0.4n", lsh="1.6n", lret="1.0n", l45="1.4n")}
print("温度 電流 向き | 寄生1倍 SPx  GLx   | 寄生2倍 SPx  GLx")
for t, il in ((25, 50), (80, 30), (80, 50), (125, 50)):
    for d in ("out", "in"):
        r = []
        for k in ("1x", "2x"):
            txt = NET.format(fet_model=fet(t), rsn="2.2", csn="2.0n", c45v="1.2u", isrc="60m", isnk="120m", il=il, **P[k])
            if d == "in":
                txt = txt.replace("Iload sw 0 {IL}", "Iload 0 sw {IL}")
            txt = txt.replace(".meas TRAN sp_min", ".meas TRAN gl_min MIN V(gl00,pg) FROM 1u TO 12u\n.meas TRAN sp_min")
            r.append(run("O_%s_%d_%d_%s" % (k, t, il, d), txt))
        print("%4d %4d %-3s | %6.2f %6.2f | %6.2f %6.2f" % (t, il, d, r[0].get("sp_min"), r[0].get("gl_min"), r[1].get("sp_min"), r[1].get("gl_min")), flush=True)
