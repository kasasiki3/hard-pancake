"""In2（とIn1）の面の上に、裏面のゲート・検出線を重ねて描く（束の真下の面に切れ目が無いかの確認）。使い方: python plot_bundle.py x0 x1 y0 y1 out.png"""
import json, sys
import matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from shapely.geometry import Polygon
from shapely.ops import unary_union

D = json.load(open("sim/loopL/copper.json"))
x0, x1, y0, y1 = map(float, sys.argv[1:5])
COL = {"VBUS": "tab:red", "GND": "tab:gray", "+3V3": "tab:olive", "GND_ISO": "tab:brown"}
SIG = {"Q1-G": "magenta", "Q3-G": "magenta", "Q5-G": "magenta", "D7-K": "cyan", "D8-K": "cyan", "D9-K": "cyan",
       "U2-SPA": "k", "U2-SPB": "k", "U2-SPC": "k", "U2-SNA": "gold", "U2-SNB": "gold", "U2-SNC": "gold", "J2-Pin_1": "tab:blue",
       "J3-Pin_1": "tab:blue", "J4-Pin_1": "tab:blue"}
fig, ax = plt.subplots(1, 2, figsize=(18, 10))
for a, ln in zip(ax, ["In2.Cu", "In1.Cu"]):
    for net, pl in D["copper"][ln].items():
        g = unary_union([Polygon(p[0], p[1:]).buffer(0) for p in pl if len(p[0]) > 2])
        for gg in getattr(g, "geoms", [g]):
            if not gg.is_empty:
                a.fill(*gg.exterior.xy, color=COL.get(net, "tab:green"), alpha=.45, lw=0)
                for h in gg.interiors:
                    a.fill(*h.xy, color="white")
    for t in D["tracks"]:
        k = t["net"][5:-1] if t["net"].startswith("Net-(") else t["net"]
        if k in SIG:
            a.plot([t["x1"], t["x2"]], [t["y1"], t["y2"]], color=SIG[k], lw=2 if t["layer"] == "B.Cu" else 1, ls="-" if t["layer"] == "B.Cu" else ":")
    a.set_xlim(x0, x1); a.set_ylim(y1, y0); a.set_aspect("equal"); a.grid(lw=.3)
    a.set_title(ln + " の面と、ゲート・検出・SHの線（実線=裏面、点線=表面）")
plt.tight_layout(); plt.savefig(sys.argv[5], dpi=100)
