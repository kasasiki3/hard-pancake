import pcbnew
b=pcbnew.LoadBoard("kicad/pancake.kicad_pcb")
for n in ["Net-(U2-SPA)","Net-(U2-SNA)","Net-(U2-SPC)","Net-(U2-SNC)","/制御 (MCU・CAN・エンコーダ)/CAN_RX","/制御 (MCU・CAN・エンコーダ)/CAN_TX"]:
    L=0
    for t in b.GetTracks():
        if t.GetNetname()==n:
            if t.Type()==pcbnew.PCB_VIA_T: print(n,"via",t.GetPosition().x/1e6,t.GetPosition().y/1e6)
            else:
                print(n,b.GetLayerName(t.GetLayer()),round(t.GetStart().x/1e6,2),round(t.GetStart().y/1e6,2),"->",round(t.GetEnd().x/1e6,2),round(t.GetEnd().y/1e6,2))
print([n for n in b.GetNetsByName().keys() if "CAN" in str(n)][:20])
