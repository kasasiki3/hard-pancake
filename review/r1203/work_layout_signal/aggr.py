import sys; sys.path.insert(0,"review/r1203/work_layout_signal")
from lib import *
import math
cu=build()
def short(n): return n.encode('ascii','replace').decode().replace("?","")
AG={"phA":"Net-(J2-Pin_1)","phB":"Net-(J3-Pin_1)","phC":"Net-(J4-Pin_1)","buckSW":"Net-(D3-K)","spA":"Net-(C45-Pad2)","spB":"Net-(C46-Pad2)","spC":"Net-(C47-Pad2)","VBUS":"VBUS","CPH":"Net-(U2-CPH)"}
# victim geometries: tracks only (+pads), per layer
def trackgeom(net):
    d={}
    for l in LAY:
        gs=[]
        for t in G["layers"][l]["tracks"]:
            if t["net"]==net: gs.append(LineString([(t["x1"],t["y1"]),(t["x2"],t["y2"])]).buffer(t["w"]/2))
        if gs: d[l]=unary_union(gs)
    return d
victims={"SOA":"Net-(U2-SOA)","SOB":"Net-(U2-SOB)","SOC":"Net-(U2-SOC)","SPA":"Net-(U2-SPA)","SNA":"Net-(U2-SNA)","SPB":"Net-(U2-SPB)","SNB":"Net-(U2-SNB)","SPC":"Net-(U2-SPC)","SNC":"Net-(U2-SNC)",
 "ISENSE_A":None,"VBUS_SENSE":None,"NTC_A":None,"NTC_B":None,"NTC_SENSE":None,"PF0":"Net-(U3-PF0)","PF1":"Net-(U3-PF1)","PA11(CAN_RX?)":"Net-(U3-PA11)","PA12":"Net-(U3-PA12)","GHA":"Net-(U2-GHA)","Q1G":"Net-(Q1-G)","GLA":"Net-(D7-K)","Q2G":"Net-(Q2-G)","GHB":"Net-(U2-GHB)","Q3G":"Net-(Q3-G)","GLB":"Net-(D8-K)","Q4G":"Net-(Q4-G)","GHC":"Net-(U2-GHC)","Q5G":"Net-(Q5-G)","GLC":"Net-(D9-K)","Q6G":"Net-(Q6-G)","VDRAIN":"Net-(U2-VDRAIN)"}
allnets={short(n):n for l in LAY for n in cu[l]}
for k in ["ISENSE_A","VBUS_SENSE","NTC_A","NTC_B","NTC_SENSE"]:
    for n in cu["F"]:
        if short(n).endswith("/"+k): victims[k]=n
for k in ["ISENSE_B","ISENSE_C"]:
    for n in cu["F"]:
        if short(n).endswith("/"+k): victims[k]=n
print("%-12s | %-6s same-layer min dist (F,B) | overlap mm2 on other layers (F,In1,In2,B)"%("victim","aggr"))
for vn,net in victims.items():
    tg=trackgeom(net)
    for an,anet in AG.items():
        if anet==net: continue
        out=[]
        mind={}
        for l in LAY:
            if l in tg and anet in cu[l]:
                mind[l]=tg[l].distance(cu[l][anet])
        ov={}
        for lv,gv in tg.items():
            for la in LAY:
                if la==lv or anet not in cu[la]: continue
                a=gv.intersection(cu[la][anet]).area
                if a>0.005: ov[(lv,la)]=a
        md=" ".join("%s:%.2f"%(l,d) for l,d in mind.items() if d<3.0)
        ovs=" ".join("%s>%s:%.2f"%(lv,la,a) for (lv,la),a in ov.items())
        if md or ovs: print("%-12s | %-6s | %-26s | %s"%(vn,an,md,ovs))
