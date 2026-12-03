import sys; sys.path.insert(0,"review/r1203/work_layout_signal")
from graph import *
import numpy as np
from shapely.geometry import LineString, Polygon
from shapely.ops import unary_union
cu=build()
def short(n): return n.encode('ascii','replace').decode().replace("?","")
def pnet(ref,num): 
    return [p["net"] for p in G["pads"] if p["ref"]==ref and p["num"]==str(num)][0]
def poly_pts(net,srcxy,dstxy,l1="F",l2="F"):
    g=NetGraph(net)
    a=g.nearest(l1,*srcxy); b=g.nearest(l2,*dstxy)
    d,p=g.path(a[1],b[1])
    return d,[(k[0],k[1]*0.05,k[2]*0.05) for k in p]
res={}
for ph,(pp,pn,nt1,nt2,shunt) in {"A":(11,12,"NT1","NT2","R11"),"B":(14,13,"NT3","NT4","R13"),"C":(21,22,"NT5","NT6","R15")}.items():
    spn=pnet("U2",pp); snn=pnet("U2",pn)
    u=lambda n:padxy("U2",n)[0]
    # destination: shunt end pads of the net-tie
    ntp=[(p["x"],p["y"]) for p in G["pads"] if p["ref"]==nt1 and p["net"]==spn][0]
    ntn=[(p["x"],p["y"]) for p in G["pads"] if p["ref"]==nt2 and p["net"]==snn][0]
    dsp,psp=poly_pts(spn,u(pp),ntp); dsn,psn=poly_pts(snn,u(pn),ntn)
    print("phase",ph,"SP path %.1f mm, SN path %.1f mm"%(dsp,dsn),"layers SP",{l:sum(math.hypot(psp[i+1][1]-psp[i][1],psp[i+1][2]-psp[i][2]) for i in range(len(psp)-1) if psp[i][0]==l and psp[i+1][0]==l) for l in LAY})
    # separation
    def sample(pts,step=0.25):
        out=[]
        for i in range(len(pts)-1):
            l,x1,y1=pts[i]; l2,x2,y2=pts[i+1]
            if l!=l2: continue
            L=math.hypot(x2-x1,y2-y1); n=max(1,int(L/step))
            for k in range(n): out.append((l,x1+(x2-x1)*(k+.5)/n,y1+(y2-y1)*(k+.5)/n,L/n))
        return out
    snl={l:unary_union([LineString([psn[i][1:],psn[i+1][1:]]) for i in range(len(psn)-1) if psn[i][0]==l and psn[i+1][0]==l and (psn[i][1:]!=psn[i+1][1:])]) for l in LAY if any(psn[i][0]==l for i in range(len(psn)))}
    seps=[(snl[l].distance(Point(x,y)),w) for l,x,y,w in sample(psp) if l in snl]
    d=np.array([s[0] for s in seps]); w=np.array([s[1] for s in seps])
    print("   SP-SN separation centreline: weighted mean %.2f median %.2f max %.2f mm; length with sep>1.5mm: %.1f mm of %.1f"%((d*w).sum()/w.sum(),np.median(d),d.max(),w[d>1.5].sum(),w.sum()))
    # loop area : closed polygon SP path + SN path reversed
    pts=[(x,y) for l,x,y in psp]+[(x,y) for l,x,y in psn[::-1]]
    P=Polygon(pts)
    ar=P.buffer(0).area
    print("   enclosed loop area (SP path + SN reversed, buffer0) %.1f mm2; shunt-end pads dist %.2f mm"%(ar, math.hypot(ntp[0]-ntn[0],ntp[1]-ntn[1])))
