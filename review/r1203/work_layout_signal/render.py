import sys; sys.path.insert(0,"review/r1203/work_layout_signal")
from lib import *
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import hashlib
cu=build()
def col(n):
    if n=="GND": return "#3366cc"
    if n=="VBUS": return "#cc2222"
    if n=="+3V3": return "#22aa44"
    if n=="+5V": return "#e08800"
    if n=="GND_ISO": return "#9933cc"
    h=int(hashlib.md5(n.encode()).hexdigest()[:6],16)
    return "#%06x"%(h|0x404040)
for l in LAY:
    fig,ax=plt.subplots(figsize=(18,14.5))
    for n,g in cu[l].items():
        geoms=[g] if g.geom_type=="Polygon" else list(g.geoms)
        for p in geoms:
            if p.geom_type!="Polygon": continue
            x,y=p.exterior.xy
            ax.fill(x,y,color=col(n),alpha=0.55,lw=0)
            for h in p.interiors:
                x,y=h.xy; ax.fill(x,y,color="white",lw=0)
    ax.set_xlim(0,92);ax.set_ylim(73,0);ax.set_aspect("equal");ax.set_title(l)
    for f in G["fps"]:
        if f["layer"]=="F": ax.text(f["x"],f["y"],f["ref"],fontsize=5)
    ax.grid(True,lw=0.2)
    fig.savefig("review/r1203/work_layout_signal/layer_%s.png"%l,dpi=90,bbox_inches="tight")
