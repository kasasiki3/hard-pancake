import pcbnew
b=pcbnew.LoadBoard("kicad/pancake.kicad_pcb")
mm=pcbnew.ToMM
for z in sorted(b.Zones(), key=lambda z:(z.GetLayer(), z.GetNetname())):
    L=b.GetLayerName(z.GetLayer())
    if L not in('In1.Cu','In2.Cu'): continue
    bb=z.GetBoundingBox()
    fp=z.GetFilledPolysList(z.GetLayer())
    area=0
    for i in range(fp.OutlineCount()):
        area+=fp.Outline(i).Area()
        for h in range(fp.HoleCount(i)): area-=fp.Hole(i,h).Area()
    print(L,z.GetNetname(),"prio",z.GetAssignedPriority(),"bbox %.1f,%.1f %.1fx%.1f"%(mm(bb.GetX()),mm(bb.GetY()),mm(bb.GetWidth()),mm(bb.GetHeight())),"filled %.1f mm2 islands %d"%(area/1e12,fp.OutlineCount()), "clr",mm(z.GetLocalClearance()) , "minthk",mm(z.GetMinThickness()), "island", z.GetIslandRemovalMode())
