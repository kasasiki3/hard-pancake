import pcbnew
a=pcbnew.LoadBoard("pancake_copy.kicad_pcb"); b=pcbnew.LoadBoard("pancake_cli.kicad_pcb")
def stat(b):
    d={}
    for z in b.Zones():
        for l in z.GetLayerSet().Seq():
            fp=z.GetFilledPolysList(l); a=sum(fp.Outline(k).Area() for k in range(fp.OutlineCount()))
            h=sum(fp.Hole(k,j).Area() for k in range(fp.OutlineCount()) for j in range(fp.HoleCount(k)))
            d[(z.m_Uuid.AsString() if hasattr(z,'m_Uuid') else z.GetZoneName(),l)]=((a-h)/1e12,z.GetNetname(),b.GetLayerName(l))
    return d
s0=stat(a);s1=stat(b)
n=0
for k in s0:
    if k in s1 and abs(s0[k][0]-s1[k][0])>0.05: n+=1;print(s0[k][1:],round(s0[k][0],2),round(s1[k][0],2))
print(n,len(s0),len(s1))
