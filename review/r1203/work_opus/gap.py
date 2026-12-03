import pcbnew,sys,itertools
b=pcbnew.LoadBoard("kicad/pancake.kicad_pcb")
fp={f.GetReference():f for f in b.GetFootprints()}
def gap(a,c):
    best=(1e9,None)
    for p in fp[a].Pads():
        for q in fp[c].Pads():
            if p.GetNetname()==q.GetNetname(): continue
            if not (p.IsOnLayer(pcbnew.F_Cu) and q.IsOnLayer(pcbnew.F_Cu)): continue
            s1=p.GetEffectivePolygon(pcbnew.F_Cu); s2=q.GetEffectivePolygon(pcbnew.F_Cu)
            # approximate by polygon vertex/segment distance via SHAPE_POLY_SET
            d=None
            o1=s1.Outline(0); o2=s2.Outline(0)
            import math
            pts1=[o1.CPoint(i) for i in range(o1.PointCount())]; pts2=[o2.CPoint(i) for i in range(o2.PointCount())]
            def segd(P,A,B):
                ax,ay,bx,by,px,py=A.x,A.y,B.x,B.y,P.x,P.y
                dx,dy=bx-ax,by-ay; L=dx*dx+dy*dy
                t=0 if L==0 else max(0,min(1,((px-ax)*dx+(py-ay)*dy)/L))
                return math.hypot(ax+t*dx-px,ay+t*dy-py)
            dd=min(min(segd(P,pts2[i],pts2[(i+1)%len(pts2)]) for i in range(len(pts2))) for P in pts1)
            dd=min(dd,min(min(segd(P,pts1[i],pts1[(i+1)%len(pts1)]) for i in range(len(pts1))) for P in pts2))
            if dd<best[0]: best=(dd,(p.GetNumber(),p.GetNetname(),q.GetNumber(),q.GetNetname()))
    return best[0]/1e6,best[1]
for a,c in [("D9","R46"),("R46","R47"),("C1","R45"),("R46","R49"),("D9","R49"),("R44","D7"),("J8","U10")]:
    print(a,c,"%.3f"%gap(a,c)[0],gap(a,c)[1])
# minimum F.Cu pad-pad gap across all diff-net SMD pairs on board (quick check via DRC setting)
print("mask expansion", b.GetDesignSettings().m_SolderMaskExpansion/1e6, "min web", b.GetDesignSettings().m_SolderMaskMinWidth/1e6)
