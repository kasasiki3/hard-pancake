import pcbnew
b=pcbnew.LoadBoard("C:/Users/naota/Documents/hard pancakes motor driver/固いパンケーキ/kicad/pancake.kicad_pcb")
mm=pcbnew.ToMM
for z in b.Zones():
    n=z.GetNetname()
    if n in ("+3V3","+5V","VBUS","GND_ISO","Net-(U10-OUT)","Net-(U10-IN)","Net-(U2-DVDD)","Net-(U1-EN)","Net-(D3-K)","Net-(U2-VCP)") :
        bb=z.GetBoundingBox()
        print(n,z.GetLayerName(),"area=%.0f mm2"%(z.GetFilledArea()/1e12),"bbox x%.1f-%.1f y%.1f-%.1f"%(mm(bb.GetX()),mm(bb.GetRight()),mm(bb.GetY()),mm(bb.GetBottom())))
# tracks summary per net
import collections
for net in ("+3V3","+5V","Net-(D3-K)","Net-(U10-OUT)","Net-(U10-IN)","Net-(U1-EN)","Net-(U2-FB)"):
    c=collections.Counter();L=collections.Counter();W=collections.defaultdict(set)
    for t in b.GetTracks():
        if t.GetNetname()==net:
            c[(t.GetClass(),t.GetLayerName())]+=1
            if t.GetClass()!="PCB_VIA": L[t.GetLayerName()]+=mm(t.GetLength()); W[t.GetLayerName()].add(round(mm(t.GetWidth()),2))
    print(net,dict(c),{k:round(v,1) for k,v in L.items()},dict(W))
