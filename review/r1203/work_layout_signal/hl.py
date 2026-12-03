import sys; sys.path.insert(0,"review/r1203/work_layout_signal")
from lib import *
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
def hl(netcolors, x0,y0,x1,y1,out,layers=("F","B"),w=9, bg=True,planes_under=None):
    fig,axs=plt.subplots(1,len(layers),figsize=(w*len(layers),w*(y1-y0)/(x1-x0)))
    if len(layers)==1: axs=[axs]
    cu=build()
    for ax,l in zip(axs,layers):
        if bg:
            for n,g in cu[l].items():
                if n in netcolors: continue
                geoms=[g] if g.geom_type=="Polygon" else list(g.geoms)
                for p in geoms:
                    if p.geom_type!="Polygon": continue
                    x,y=p.exterior.xy; ax.fill(x,y,color="#dde3ee" if n=="GND" else "#e8d8d8",lw=0)
                    for h in p.interiors: 
                        x,y=h.xy; ax.fill(x,y,color="white",lw=0)
        for n,(c,lab) in netcolors.items():
            g=cu[l].get(n)
            if g is None: continue
            geoms=[g] if g.geom_type=="Polygon" else list(g.geoms)
            for p in geoms:
                if p.geom_type!="Polygon": continue
                x,y=p.exterior.xy; ax.fill(x,y,color=c,lw=0)
                for h in p.interiors:
                    x,y=h.xy; ax.fill(x,y,color="white",lw=0)
        for v in G["vias"]:
            if x0<=v["x"]<=x1 and y0<=v["y"]<=y1 and v["net"] in netcolors:
                ax.add_patch(plt.Circle((v["x"],v["y"]),v["drill"]/2,color="k"))
        ax.set_xlim(x0,x1);ax.set_ylim(y1,y0);ax.set_aspect("equal");ax.set_title(l);ax.grid(True,lw=0.2)
    import matplotlib.patches as mp
    axs[0].legend(handles=[mp.Patch(color=c,label=lab) for n,(c,lab) in netcolors.items()],fontsize=6,loc="lower left")
    fig.savefig(out,dpi=100,bbox_inches="tight")
