import pcbnew,sys,matplotlib
matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon,Circle
b=pcbnew.LoadBoard(sys.argv[1])
x0,y0,x1,y1=map(float,sys.argv[2:6]); out=sys.argv[6]
T=pcbnew.ToMM
cols={"VBUS":"red","GND":"gray","GND_ISO":"olive","+3V3":"orange","+5V":"gold"}
def col(n): return cols.get(n, "C%d"%(hash(n)%10))
L=[("F.Cu",pcbnew.F_Cu),("In1.Cu",pcbnew.In1_Cu),("In2.Cu",pcbnew.In2_Cu),("B.Cu",pcbnew.B_Cu)]
fig,axs=plt.subplots(2,2,figsize=(16,16*(y1-y0)/(x1-x0)+1))
for ax,(nm,l) in zip(axs.flat,L):
    for z in b.Zones():
        if not z.IsOnLayer(l): continue
        ps=z.GetFilledPolysList(l)
        for i in range(ps.OutlineCount()):
            o=ps.Outline(i); pts=[(T(o.CPoint(k).x),T(o.CPoint(k).y)) for k in range(o.PointCount())]
            if pts: ax.add_patch(Polygon(pts,closed=True,fc=col(z.GetNetname()),alpha=.35,ec="none"))
    for t in b.GetTracks():
        if t.Type()==pcbnew.PCB_VIA_T:
            ax.add_patch(Circle((T(t.GetPosition().x),T(t.GetPosition().y)),T(t.GetWidth(pcbnew.F_Cu))/2,fc=col(t.GetNetname()),ec="k",lw=.3))
        elif t.GetLayer()==l:
            ax.plot([T(t.GetStart().x),T(t.GetEnd().x)],[T(t.GetStart().y),T(t.GetEnd().y)],lw=T(t.GetWidth())*72*16/(x1-x0)/2.6,color=col(t.GetNetname()),solid_capstyle="round")
    for f in b.GetFootprints():
        for p in f.Pads():
            if not p.IsOnLayer(l): continue
            bb=p.GetBoundingBox()
            ax.add_patch(Polygon([(T(bb.GetX()),T(bb.GetY())),(T(bb.GetRight()),T(bb.GetY())),(T(bb.GetRight()),T(bb.GetBottom())),(T(bb.GetX()),T(bb.GetBottom()))],fc=col(p.GetNetname()),ec="k",lw=.4,alpha=.8))
        q=f.GetPosition()
        if x0<T(q.x)<x1 and y0<T(q.y)<y1 and l==pcbnew.F_Cu: ax.text(T(q.x),T(q.y),f.GetReference(),fontsize=7)
    ax.set_xlim(x0,x1);ax.set_ylim(y1,y0);ax.set_aspect("equal");ax.set_title(nm);ax.grid(alpha=.3)
plt.tight_layout();plt.savefig(out,dpi=90)
