import pcbnew,sys
b=pcbnew.LoadBoard("../../../kicad/pancake.kicad_pcb");T=pcbnew.ToMM
x0,y0,x1,y1=map(float,sys.argv[1:5])
for i,z in enumerate(b.Zones()):
    bb=z.GetBoundingBox()
    if T(bb.GetRight())<x0 or T(bb.GetX())>x1 or T(bb.GetBottom())<y0 or T(bb.GetY())>y1: continue
    ls=[b.GetLayerName(l) for l in z.GetLayerSet().Seq()]
    o=z.Outline().Outline(0)
    pts=[(round(T(o.CPoint(k).x),2),round(T(o.CPoint(k).y),2)) for k in range(o.PointCount())]
    print(i,z.GetNetname(),ls,"prio",z.GetAssignedPriority(),"name",z.GetZoneName(),"clr",T(z.GetLocalClearance() or 0),"pts",len(pts),pts[:40])
