import pcbnew,sys
b=pcbnew.LoadBoard("review/r1203/work_layout_power/pancake_cli.kicad_pcb")
def stat(b):
    d={}
    for z in b.Zones():
        for l in z.GetLayerSet().Seq():
            fp=z.GetFilledPolysList(l); a=sum(fp.Outline(k).Area() for k in range(fp.OutlineCount()))
            h=0
            for k in range(fp.OutlineCount()):
                for j in range(fp.HoleCount(k)): h+=fp.Hole(k,j).Area()
            d[(z.GetNetname(),b.GetLayerName(l),z.GetAssignedPriority(),z.GetZoneName() or z.m_Uuid.AsString() if hasattr(z,'m_Uuid') else '')]=(a-h)/1e12
    return d
s0=stat(b)
f=pcbnew.ZONE_FILLER(b); f.Fill(b.Zones())
s1=stat(b)
n=0
for k in s0:
    if abs(s0[k]-s1[k])>0.05: n+=1; print(k,round(s0[k],2),round(s1[k],2))
print("diff zones",n,"of",len(s0))
pcbnew.SaveBoard("review/r1203/work_layout_power/pancake_refilled.kicad_pcb",b)
