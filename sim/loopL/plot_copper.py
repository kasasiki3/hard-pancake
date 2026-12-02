"""copper.json の4層を相ごとに図にする（確認用）。"""
import json, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from shapely.geometry import Polygon
from shapely.ops import unary_union

D = json.load(open("sim/loopL/copper.json"))
COL = {"VBUS": "tab:red", "GND": "tab:gray", "Net-(J2-Pin_1)": "tab:blue", "Net-(J3-Pin_1)": "tab:blue", "Net-(J4-Pin_1)": "tab:blue",
       "Net-(C45-Pad2)": "tab:green", "Net-(C46-Pad2)": "tab:green", "Net-(C47-Pad2)": "tab:green",
       "Net-(Q1-G)": "magenta", "Net-(Q3-G)": "magenta", "Net-(Q5-G)": "magenta", "Net-(D7-K)": "cyan", "Net-(D8-K)": "cyan", "Net-(D9-K)": "cyan",
       "Net-(U2-SPA)": "black", "Net-(U2-SPB)": "black", "Net-(U2-SPC)": "black", "Net-(U2-SNA)": "gold", "Net-(U2-SNB)": "gold", "Net-(U2-SNC)": "gold"}
x0, x1, y0, y1 = map(float, sys.argv[1:5])
fig, ax = plt.subplots(1, 4, figsize=(24, 8))
for a, ln in zip(ax, ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]):
    for net, pl in D["copper"][ln].items():
        g = unary_union([Polygon(p[0], p[1:]).buffer(0) for p in pl if len(p[0]) > 2])
        for gg in getattr(g, "geoms", [g]):
            if gg.is_empty:
                continue
            a.fill(*gg.exterior.xy, color=COL.get(net, "tab:orange"), alpha=.6, lw=0)
            for h in gg.interiors:
                a.fill(*h.xy, color="white")
    for v in D["vias"]:
        a.plot(v["x"], v["y"], ".", ms=2, color="k")
    if ln == "F.Cu":
        for p in D["pads"]:
            if x0 < p["x"] < x1 and y0 < p["y"] < y1:
                a.text(p["x"], p["y"], "%s.%s" % (p["ref"], p["num"]), fontsize=6)
    a.set_xlim(x0, x1); a.set_ylim(y1, y0); a.set_aspect("equal"); a.set_title(ln); a.grid(lw=.3)
plt.tight_layout(); plt.savefig(sys.argv[5], dpi=110)
