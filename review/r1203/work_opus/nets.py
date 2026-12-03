import pcbnew,sys
b=pcbnew.LoadBoard("../../../kicad/pancake.kicad_pcb");T=pcbnew.ToMM
for n in sys.argv[1:]:
    for f in b.GetFootprints():
        for p in f.Pads():
            if p.GetNetname().endswith(n): print(n,"PAD",f.GetReference(),p.GetNumber(),round(T(p.GetPosition().x),3),round(T(p.GetPosition().y),3))
    for t in b.GetTracks():
        if not t.GetNetname().endswith(n): continue
        if t.Type()==pcbnew.PCB_VIA_T: print(n,"VIA",round(T(t.GetPosition().x),3),round(T(t.GetPosition().y),3))
        else: print(n,b.GetLayerName(t.GetLayer()),round(T(t.GetStart().x),3),round(T(t.GetStart().y),3),"->",round(T(t.GetEnd().x),3),round(T(t.GetEnd().y),3),T(t.GetWidth()))
