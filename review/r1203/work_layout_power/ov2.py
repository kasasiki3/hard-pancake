import pcbnew
b=pcbnew.LoadBoard("kicad/pancake.kicad_pcb")
mm=pcbnew.ToMM
print(b.GetBoardEdgesBoundingBox().GetOrigin().x/1e6,b.GetBoardEdgesBoundingBox().GetOrigin().y/1e6,b.GetBoardEdgesBoundingBox().GetWidth()/1e6,b.GetBoardEdgesBoundingBox().GetHeight()/1e6)
for i,z in enumerate(b.Zones()):
    ls=[b.GetLayerName(l) for l in z.GetLayerSet().Seq()]
    for l in z.GetLayerSet().Seq():
        fp=z.GetFilledPolysList(l)
        n=fp.OutlineCount()
        a=sum(fp.Outline(k).Area() for k in range(n))/1e12 if n else 0
        print(i,z.GetNetname(),b.GetLayerName(l),"prio",z.GetAssignedPriority(),"rule",z.GetIsRuleArea(),"fillOutlines",n,"fillarea",round(a,1),"conn",z.GetPadConnection(),"gap",mm(z.GetThermalReliefGap()),"spoke",mm(z.GetThermalReliefSpokeWidth()),"minw",mm(z.GetMinThickness()),"island",z.GetIslandRemovalMode(), "bbox",[round(x/1e6,1) for x in (z.GetBoundingBox().GetX(),z.GetBoundingBox().GetY(),z.GetBoundingBox().GetWidth(),z.GetBoundingBox().GetHeight())])
