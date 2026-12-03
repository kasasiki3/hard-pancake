import json,sys,matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon,Circle
g=json.load(open(sys.argv[1]));x0,y0,x1,y1=map(float,sys.argv[2:6]);out=sys.argv[6]
cols={"VBUS":"red","GND":"dimgray","GND_ISO":"olive","+3V3":"orange","+5V":"gold"}
import zlib
def col(n): return cols.get(n,"C%d"%(zlib.crc32(n.encode())%10))
fig,axs=plt.subplots(2,2,figsize=(18,18*(y1-y0)/(x1-x0)+1))
sc=18/2/(x1-x0)*72
for ax,nm in zip(axs.flat,["F.Cu","In1.Cu","In2.Cu","B.Cu"]):
    for l,n,pts in g["zones"]:
        if l==nm and pts: ax.add_patch(Polygon(pts,fc=col(n),alpha=.3,ec="none"))
    for l,n,a,b_,c,d,w in g["tracks"]:
        if l==nm: ax.plot([a,c],[b_,d],lw=w*sc,color=col(n),solid_capstyle="round",alpha=.9)
    for ls,n,pts in g["pads"]:
        if nm in ls and pts: ax.add_patch(Polygon(pts,fc=col(n),ec="k",lw=.4,alpha=.85))
    for n,x,y,w in g["vias"]: ax.add_patch(Circle((x,y),w/2,fc=col(n),ec="k",lw=.4))
    if nm=="F.Cu":
        for r,x,y in g["refs"]:
            if x0<x<x1 and y0<y<y1: ax.text(x,y,r,fontsize=8,color="blue")
    ax.set_xlim(x0,x1);ax.set_ylim(y1,y0);ax.set_aspect("equal");ax.set_title(nm);ax.grid(alpha=.3)
    ax.set_xticks(range(int(x0),int(x1)+1));ax.set_yticks(range(int(y0),int(y1)+1));ax.tick_params(labelsize=6)
plt.tight_layout();plt.savefig(out,dpi=80)
