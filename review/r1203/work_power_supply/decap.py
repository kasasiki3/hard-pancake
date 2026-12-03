import pcbnew, math, sys
b=pcbnew.LoadBoard("C:/Users/naota/Documents/hard pancakes motor driver/固いパンケーキ/kicad/pancake.kicad_pcb")
mm=pcbnew.ToMM
pads={}
for fp in b.GetFootprints():
    for p in fp.Pads():
        pads.setdefault(p.GetNetname(),[]).append((fp.GetReference(),p.GetNumber(),mm(p.GetPosition().x),mm(p.GetPosition().y),fp.GetLayerName()))
def near(ic,pin,net,pre="C"):
    ip=[p for p in pads[net] if p[0]==ic and p[1]==pin][0]
    res=[]
    for p in pads[net]:
        if p[0].startswith(pre):
            res.append((math.hypot(p[2]-ip[2],p[3]-ip[3]),p[0],p[1]))
    res.sort()
    return ip,res[:6]
checks=[("U3","24","+3V3"),("U3","36","+3V3"),("U3","48","+3V3"),("U3","1","+3V3"),("U3","21","+3V3"),("U3","20","+3V3"),
("U2","26","+3V3"),("U2","36","Net-(U2-DVDD)"),("U2","6","VBUS"),("U2","47","VBUS"),("U2","5","Net-(U2-VCP)"),
("U1","1","Net-(U1-EN)"),("U1","5","+3V3"),("U6","1","+3V3"),("U6","8","Net-(U10-OUT)"),("U10","1","Net-(U10-IN)"),("U10","3","Net-(U10-OUT)"),
("U7","5","+3V3"),("U8","5","+3V3"),("U9","5","+3V3"),("U4","5","+3V3"),("U5","5","+5V"),("J5","1","+3V3"),("J6","1","+5V"),("D2","1","+5V"),("L1","2","+5V")]
for ic,pin,net in checks:
    ip,r=near(ic,pin,net)
    print(ic,pin,net,"(%.1f,%.1f)"%(ip[2],ip[3]),ip[4],[("%s.%s %.1f"%(x[1],x[2],x[0])) for x in r])
