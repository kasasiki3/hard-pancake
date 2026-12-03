import sys; sys.path.insert(0,"review/r1203/work_layout_signal")
from lib import *
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
import hashlib, re
def short(n): return n.encode('ascii','replace').decode().replace("?","")
def zoom(layers, x0,y0,x1,y1, out, nets=None, labelpads=True, figw=16, planes=True, dpi=100):
    cu=build()
    fig,axs=plt.subplots(1,len(layers),figsize=(figw*len(layers)/ (1 if len(layers)==1 else 1.6),figw*(y1-y0)/(x1-x0)))
    if len(layers)==1: axs=[axs]
    pal=["#e6194b","#3cb44b","#4363d8","#f58231","#911eb4","#008080","#9a6324","#800000","#808000","#000075","#f032e6","#469990"]
    for ax,l in zip(axs,layers):
        ax.set_title(l)
        i=0
        for n,g in cu[l].items():
            if g.is_empty: continue
            if n=="GND": c="#bbccee"
            elif n=="VBUS": c="#f0b0b0"
            elif n=="+3V3": c="#c0e8c0"
            elif n=="GND_ISO": c="#e0c0f0"
            elif n.startswith("Net-(J") and "Pin_1" in n: c="#ffd070"
            else:
                c=pal[int(hashlib.md5(n.encode()).hexdigest()[:4],16)%len(pal)]
            geoms=[g] if g.geom_type=="Polygon" else list(g.geoms)
            for p in geoms:
                if p.geom_type!="Polygon": continue
                x,y=p.exterior.xy; ax.fill(x,y,color=c,alpha=0.7 if c[0]=="#" and len(c)==7 else .7,lw=0)
                for h in p.interiors:
                    x,y=h.xy; ax.fill(x,y,color="white",lw=0)
        # via labels
        for v in G["vias"]:
            if x0<=v["x"]<=x1 and y0<=v["y"]<=y1:
                ax.add_patch(plt.Circle((v["x"],v["y"]),v["drill"]/2,color="k",fill=True))
        for p in G["pads"]:
            if l in p["layers"] and x0<=p["x"]<=x1 and y0<=p["y"]<=y1 and labelpads and p["drill"]==0:
                ax.text(p["x"],p["y"],p["ref"]+"."+p["num"],fontsize=5,ha="center",va="center")
        ax.set_xlim(x0,x1);ax.set_ylim(y1,y0);ax.set_aspect("equal");ax.grid(True,lw=0.2)
    fig.savefig(out,dpi=dpi,bbox_inches="tight")
if __name__=="__main__":
    a=sys.argv
    zoom(a[1].split(","),*map(float,a[2:6]),a[6])
