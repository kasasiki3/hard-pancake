import pcbnew
b=pcbnew.LoadBoard("kicad/pancake.kicad_pcb")
def width_at(x, net, layer):
    tot=[]
    for z in b.Zones():
        if z.GetNetname()!=net or not z.IsOnLayer(layer): continue
        ps=z.GetFilledPolysList(layer)
        for i in range(ps.OutlineCount()):
            # sample y from 0..75 step 0.02
            pass
    # rasterize: test point containment
    ys=[]; y=0.0
    hits=0
    for k in range(0,4000):
        yy=k*0.02
        p=pcbnew.VECTOR2I(int(x*1e6),int(yy*1e6))
        inside=False
        for z in b.Zones():
            if z.GetNetname()==net and z.IsOnLayer(layer) and z.GetFilledPolysList(layer).Contains(p): inside=True;break
        if not inside:
            for pad in b.GetPads():
                if pad.GetNetname()==net and pad.IsOnLayer(layer) and pad.HitTest(p): inside=True;break
        if inside: hits+=1; ys.append(yy)
    segs=[];
    for yy in ys:
        if segs and abs(yy-segs[-1][1]-0.02)<1e-6: segs[-1][1]=yy
        else: segs.append([yy,yy])
    return hits*0.02,[(round(a,2),round(c,2)) for a,c in segs]
for x in [25.0,25.5,26.0,26.9,27.5,28.0]:
    for L,n in [(pcbnew.F_Cu,"F"),(pcbnew.In2_Cu,"In2"),(pcbnew.B_Cu,"B"),(pcbnew.In1_Cu,"In1")]:
        w,s=width_at(x,"VBUS",L)
        print(x,n,round(w,2),s)
