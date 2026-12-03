import pcbnew,sys
b=pcbnew.LoadBoard("kicad/pancake.kicad_pcb")
x0,y0,x1,y1=map(float,sys.argv[1:5])
T=pcbnew.ToMM
def inb(x,y): return x0<=x<=x1 and y0<=y<=y1
for f in b.GetFootprints():
    for p in f.Pads():
        q=p.GetPosition()
        if inb(T(q.x),T(q.y)):
            print("PAD",f.GetReference(),p.GetNumber(),p.GetNetname(),round(T(q.x),3),round(T(q.y),3),"size",round(T(p.GetSize(pcbnew.F_Cu).x),2),round(T(p.GetSize(pcbnew.F_Cu).y),2),"rot",f.GetOrientationDegrees(), "TH" if p.GetAttribute()==pcbnew.PAD_ATTRIB_PTH else "")
for t in b.GetTracks():
    s,e=t.GetStart(),t.GetEnd()
    if inb(T(s.x),T(s.y)) or inb(T(e.x),T(e.y)):
        if t.Type()==pcbnew.PCB_VIA_T: print("VIA",t.GetNetname(),round(T(s.x),3),round(T(s.y),3),T(t.GetWidth(pcbnew.F_Cu)),T(t.GetDrillValue()))
        else: print("TRK",b.GetLayerName(t.GetLayer()),t.GetNetname(),round(T(s.x),3),round(T(s.y),3),"->",round(T(e.x),3),round(T(e.y),3),"w",T(t.GetWidth()))
