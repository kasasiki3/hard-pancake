import pcbnew, math, heapq
b=pcbnew.LoadBoard("C:/Users/naota/Documents/hard pancakes motor driver/固いパンケーキ/kicad/pancake.kicad_pcb")
mm=pcbnew.ToMM
def build(net):
    # nodes: points rounded to 0.01mm, edges tracks (cost=length, width) ; vias connect layers
    G={}
    def add(a,bb,w,l):
        G.setdefault(a,[]).append((bb,w,l)); G.setdefault(bb,[]).append((a,w,l))
    for t in b.GetTracks():
        if t.GetNetname()!=net: continue
        if t.GetClass()=="PCB_VIA":
            p=t.GetPosition(); k=(round(mm(p.x),2),round(mm(p.y),2))
            add((k,'F.Cu'),(k,'B.Cu'),0,0); add((k,'F.Cu'),(k,'In1.Cu'),0,0); add((k,'F.Cu'),(k,'In2.Cu'),0,0)
        else:
            s=t.GetStart();e=t.GetEnd()
            a=((round(mm(s.x),2),round(mm(s.y),2)),t.GetLayerName()); c=((round(mm(e.x),2),round(mm(e.y),2)),t.GetLayerName())
            add(a,c,mm(t.GetWidth()),mm(t.GetLength()))
    return G
def padnode(fp,pad):
    p=pad.GetPosition();return ((round(mm(p.x),2),round(mm(p.y),2)),fp.GetLayerName())
def snap(G,node,tol=0.15):
    best=None
    for n in G:
        if n[1]!=node[1]: continue
        d=math.hypot(n[0][0]-node[0][0],n[0][1]-node[0][1])
        if d<=tol and (best is None or d<best[0]): best=(d,n)
    return best[1] if best else None
def dist(G,a,b_):
    a=snap(G,a);b_=snap(G,b_)
    if a is None or b_ is None: return None
    D={a:0};pq=[(0,a)]
    while pq:
        d,u=heapq.heappop(pq)
        if u==b_: return d
        if d>D[u]: continue
        for v,w,l in G[u]:
            nd=d+l
            if nd<D.get(v,1e9): D[v]=nd;heapq.heappush(pq,(nd,v))
    return None
fps={f.GetReference():f for f in b.GetFootprints()}
def pad(ref,num):
    for p in fps[ref].Pads():
        if p.GetNumber()==str(num): return fps[ref],p
pairs=[("U3","24","+3V3","C32","1"),("U3","36","+3V3","C30","1"),("U3","48","+3V3","C29","1"),("U3","1","+3V3","C28","1"),("U3","21","+3V3","C34","1"),("U3","20","+3V3","C34","1"),("U3","20","+3V3","C33","1"),("U3","24","+3V3","C31","1"),
("U2","26","+3V3","C11","1"),("U2","36","Net-(U2-DVDD)","C10","1"),("U2","6","VBUS","C12","1"),("U2","47","VBUS","C14","1"),("U2","6","VBUS","C13","1"),("U2","47","VBUS","C13","1"),("U2","5","Net-(U2-VCP)","C15","1"),
("U1","1","Net-(U1-EN)","C4","1"),("U1","5","+3V3","C5","1"),("U6","1","+3V3","C39","1"),("U6","8","Net-(U10-OUT)","C42","1"),("U6","8","Net-(U10-OUT)","C41","1"),("U10","1","Net-(U10-IN)","C43","1"),("U10","3","Net-(U10-OUT)","C41","1"),
("U7","5","+3V3","C48","1"),("U8","5","+3V3","C48","1"),("U9","5","+3V3","C48","1"),("U5","5","+5V","C50","1"),("U4","5","+3V3","C49","1"),("L1","2","+5V","C18","1"),("D2","1","+5V","C18","1")]
cache={}
for ic,pin,net,cap,cp in pairs:
    if net not in cache: cache[net]=build(net)
    G=cache[net]
    f1,p1=pad(ic,pin);f2,p2=pad(cap,cp)
    d=dist(G,padnode(f1,p1),padnode(f2,p2))
    # also cap GND pad nearest ground via / pad to IC gnd? skip
    print("%s.%s <-> %s.%s  net=%s  trace path=%s"%(ic,pin,cap,cp,net,("%.1f mm"%d) if d is not None else "no direct F/B track path (plane/zone or via-only)"))
