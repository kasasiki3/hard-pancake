import pcbnew, collections
b=pcbnew.LoadBoard("kicad/pancake.kicad_pcb")
mm=pcbnew.ToMM
ds=b.GetDesignSettings()
print("copper layers",b.GetCopperLayerCount())
st=b.GetStackupOrNull() if hasattr(b,'GetStackupOrNull') else None
try:
    s=b.GetDesignSettings().GetStackupDescriptor()
    for it in s.GetList():
        print(it.GetTypeName(), it.GetLayerName() if hasattr(it,'GetLayerName') else '', mm(it.GetThickness()), it.GetMaterial())
except Exception as e: print("stk err",e)
print("tracks by layer/net width")
c=collections.Counter()
for t in b.GetTracks():
    if t.GetClass()=="PCB_TRACK":
        c[(b.GetLayerName(t.GetLayer()),round(mm(t.GetWidth()),3))]+=1
for k,v in sorted(c.items()): print(k,v)
print("vias",collections.Counter((round(mm(v.GetDrill()),2),round(mm(v.GetWidth(pcbnew.F_Cu)),2)) for v in b.GetTracks() if v.GetClass()=="PCB_VIA"))
print("zones")
for z in b.Zones():
    print(z.GetNetname(), [b.GetLayerName(l) for l in z.GetLayerSet().Seq()], "prio",z.GetAssignedPriority(), "area",round(z.GetOutline().Area()/1e12,1), "fill",z.IsFilled(), "rkeep",z.GetIsRuleArea() , "thermal", z.GetPadConnection(), mm(z.GetThermalReliefGap()), mm(z.GetThermalReliefSpokeWidth()), "minw",mm(z.GetMinThickness()), "island",z.GetIslandRemovalMode())
