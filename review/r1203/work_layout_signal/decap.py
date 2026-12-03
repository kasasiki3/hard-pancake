import sys; sys.path.insert(0,"review/r1203/work_layout_signal")
from lib import *
import math
def short(n): return n.encode('ascii','replace').decode().replace("?","")
pads=G["pads"]
gndvias=[(v["x"],v["y"]) for v in G["vias"] if v["net"]=="GND"]
def nearest_gndvia(x,y):
    return min((math.hypot(x-a,y-b),(a,b)) for a,b in gndvias)
def report(ic,pins=None):
    ps=[p for p in pads if p["ref"]==ic and p["net"] in("+3V3","+5V","VBUS","Net-(U2-DVDD)","Net-(U10-OUT)","Net-(U10-IN)") and p["layers"]==["F"] or (p["ref"]==ic and p["net"] in("+3V3","+5V","VBUS","Net-(U2-DVDD)") and "F" in p["layers"])]
    for p in ps:
        if pins and p["num"] not in pins: continue
        best=[]
        for c in pads:
            if c["ref"].startswith("C") and c["net"]==p["net"] and c["ref"]!=ic and "F" in c["layers"]:
                d=math.hypot(c["x"]-p["x"],c["y"]-p["y"])
                # cap other pad
                oth=[q for q in pads if q["ref"]==c["ref"] and q is not c][0]
                best.append((d,c["ref"],c,oth))
        best.sort(key=lambda t:t[0])
        out=[]
        for d,r,c,oth in best[:2]:
            dg,xy=nearest_gndvia(oth["x"],oth["y"])
            out.append("%s %.1fmm (other pad net %s, GNDvia %.2fmm)"%(r,d,short(oth["net"]),dg))
        print(ic,p["num"],short(p["net"]),"(%.1f,%.1f)"%(p["x"],p["y"]),"|"," ; ".join(out))
for ic in ["U3","U2","U1","U6","U10","U7","U8","U9"]:
    print("==",ic); report(ic)
