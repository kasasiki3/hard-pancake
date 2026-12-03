import sys; sys.path.insert(0,"review/r1203/work_layout_signal")
from lib import *
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
cu=build()
def overlay(trk_layer, plane_layer, nets, x0,y0,x1,y1,out,w=14,colors=None):
    fig,ax=plt.subplots(figsize=(w,w*(y1-y0)/(x1-x0)))
    pc={"GND":"#b8c8ee","VBUS":"#f0a0a0","+3V3":"#b0e0b0","GND_ISO":"#e0b8f0"}
    for n,g in cu[plane_layer].items():
        c=pc.get(n,"#ffd890")
        geoms=[g] if g.geom_type=="Polygon" else list(g.geoms)
        for p in geoms:
            if p.geom_type!="Polygon": continue
            x,y=p.exterior.xy; ax.fill(x,y,color=c,lw=0)
            for h in p.interiors:
                x,y=h.xy; ax.fill(x,y,color="white",lw=0)
    import itertools
    cyc=itertools.cycle(["#c00000","#0000c0","#006000","#a000a0","#008080","#000000","#a06000","#606060"])
    from matplotlib.patches import Patch
    hs=[]
    for n,lab in nets:
        g=cu[trk_layer].get(n)
        if g is None: continue
        c=next(cyc); hs.append(Patch(color=c,label=lab))
        geoms=[g] if g.geom_type=="Polygon" else list(g.geoms)
        for p in geoms:
            if p.geom_type!="Polygon": continue
            x,y=p.exterior.xy; ax.fill(x,y,color=c,lw=0)
    for v in G["vias"]:
        if x0<=v["x"]<=x1 and y0<=v["y"]<=y1: ax.add_patch(plt.Circle((v["x"],v["y"]),v["drill"]/2,color="k"))
    ax.legend(handles=hs,fontsize=7,loc="lower left")
    ax.set_xlim(x0,x1);ax.set_ylim(y1,y0);ax.set_aspect("equal");ax.grid(True,lw=0.2)
    fig.savefig(out,dpi=100,bbox_inches="tight")
