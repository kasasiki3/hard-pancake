import pcbnew,math
b=pcbnew.LoadBoard("kicad/pancake.kicad_pcb")
def segs(n): return [t for t in b.GetTracks() if t.GetNetname()==n and t.Type()==pcbnew.PCB_TRACE_T]
def d(p,a,c):
    ax,ay,bx,by=a.x,a.y,c.x,c.y;dx,dy=bx-ax,by-ay;L=dx*dx+dy*dy
    t=0 if L==0 else max(0,min(1,((p.x-ax)*dx+(p.y-ay)*dy)/L));return math.hypot(ax+t*dx-p.x,ay+t*dy-p.y)
nets=[n for n in b.GetNetsByName().keys()]
def find(s): return [str(n) for n in nets if s in str(n)]
print(find("NTC"),find("FAULT"))
def par(n1,n2,th=0.6):
    L=0;mn=9
    for t in segs(n1):
        for k in range(21):
            p=t.GetStart()+ (t.GetEnd()-t.GetStart())*k/20 if False else pcbnew.VECTOR2I(int(t.GetStart().x+(t.GetEnd().x-t.GetStart().x)*k/20),int(t.GetStart().y+(t.GetEnd().y-t.GetStart().y)*k/20))
            for u in segs(n2):
                if u.GetLayer()!=t.GetLayer(): continue
                g=(d(p,u.GetStart(),u.GetEnd())-(t.GetWidth()+u.GetWidth())/2)/1e6
                mn=min(mn,g)
                if g<th: L+=t.GetLength()/20/1e6;break
    return round(mn,3),round(L,1)
for a in find("NTC"):
    for c in find("FAULT")+find("VBUS_SENSE"):
        print(a,c,par(a,c))
