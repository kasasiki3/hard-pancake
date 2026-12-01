# Render geom.json per copper layer colored by net
import json, sys
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as MPoly, Circle
from matplotlib.path import Path
from matplotlib.patches import PathPatch
G=json.load(open(sys.argv[1])); out=sys.argv[2]
xr=(float(sys.argv[3]),float(sys.argv[4])) if len(sys.argv)>4 else (-1,93)
yr=(float(sys.argv[5]),float(sys.argv[6])) if len(sys.argv)>6 else (-1,74)
tag=sys.argv[7] if len(sys.argv)>7 else ""
COL={"VBUS":"#e41a1c","GND":"#4daf4a","GND_ISO":"#a65628","+3V3":"#377eb8","+5V":"#00bcd4",
     "Net-(J1-Pin_2)":"#984ea3","Net-(J2-Pin_1)":"#ff7f00","Net-(J3-Pin_1)":"#ff7f00","Net-(J4-Pin_1)":"#ff7f00",
     "Net-(C45-Pad2)":"#f781bf","Net-(C46-Pad2)":"#f781bf","Net-(C47-Pad2)":"#f781bf","Net-(D3-K)":"#ffd92f"}
col=lambda n: COL.get(n,"#222222")
def patch(poly,fc,alpha,ec="none",lw=0):
    verts=[];codes=[]
    for ring in [poly["o"]]+poly["h"]:
        if len(ring)<3: continue
        verts+=ring+[ring[0]]; codes+=[Path.MOVETO]+[Path.LINETO]*(len(ring)-1)+[Path.CLOSEPOLY]
    return PathPatch(Path(verts,codes),fc=fc,ec=ec,lw=lw,alpha=alpha)
w=(xr[1]-xr[0]); h=(yr[1]-yr[0]); s=18.0/max(w,h)
for lname,L in G["layers"].items():
    fig,ax=plt.subplots(figsize=(w*s+0.5,h*s+0.5),dpi=110)
    for z in sorted(L["zones"],key=lambda z:z["pri"]):
        for p in z["polys"]: ax.add_patch(patch(p,col(z["net"]),0.5))
    for t in L["tracks"]:
        ax.plot([t["s"][0],t["e"][0]],[t["s"][1],t["e"][1]],color=col(t["net"]),lw=t["w"]*72*s*110/110,solid_capstyle="round",alpha=0.9)
    for p in L["pads"]:
        for q in p["polys"]: ax.add_patch(patch(q,col(p["net"]),0.95,"k",0.3))
    for v in G["vias"]:
        ax.add_patch(Circle(v["pos"],v["d"]/2,fc=col(v["net"]),ec="k",lw=0.3))
        ax.add_patch(Circle(v["pos"],v["drill"]/2,fc="white",ec="none"))
    for f in G["fps"]:
        x,y=f["pos"]
        if xr[0]<=x<=xr[1] and yr[0]<=y<=yr[1]: ax.text(x,y,f["ref"],fontsize=max(4,7*s/0.2*0.2),ha="center",va="center",color="k",alpha=0.8)
    ax.set_xlim(*xr); ax.set_ylim(yr[1],yr[0]); ax.set_aspect("equal")
    import numpy as np
    st=1 if w<30 else 5
    ax.set_xticks(np.arange(int(xr[0]),int(xr[1])+1,st)); ax.set_yticks(np.arange(int(yr[0]),int(yr[1])+1,st)); ax.grid(lw=0.2,color="#888")
    ax.tick_params(labelsize=6)
    ax.set_title(lname+" red=VBUS green=GND blue=3V3 orange=SHx pink=SPx purple=BATT- brown=GND_ISO cyan=5V yellow=SW",fontsize=8)
    fig.tight_layout(); fig.savefig(f"{out}/net_{lname}{tag}.png"); plt.close(fig)
print("done")
