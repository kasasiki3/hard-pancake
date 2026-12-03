import pcbnew,sys,json
b=pcbnew.LoadBoard(sys.argv[1]);T=pcbnew.ToMM
L={"F.Cu":pcbnew.F_Cu,"In1.Cu":pcbnew.In1_Cu,"In2.Cu":pcbnew.In2_Cu,"B.Cu":pcbnew.B_Cu}
g={"zones":[],"tracks":[],"vias":[],"pads":[],"refs":[]}
for z in b.Zones():
    for nm,l in L.items():
        if not z.IsOnLayer(l): continue
        ps=z.GetFilledPolysList(l)
        for i in range(ps.OutlineCount()):
            o=ps.Outline(i); g["zones"].append([nm,z.GetNetname(),[(T(o.CPoint(k).x),T(o.CPoint(k).y)) for k in range(o.PointCount())]])
for t in b.GetTracks():
    if t.Type()==pcbnew.PCB_VIA_T: g["vias"].append([t.GetNetname(),T(t.GetPosition().x),T(t.GetPosition().y),T(t.GetWidth(pcbnew.F_Cu))])
    else: g["tracks"].append([b.GetLayerName(t.GetLayer()),t.GetNetname(),T(t.GetStart().x),T(t.GetStart().y),T(t.GetEnd().x),T(t.GetEnd().y),T(t.GetWidth())])
for f in b.GetFootprints():
    q=f.GetPosition(); g["refs"].append([f.GetReference(),T(q.x),T(q.y)])
    for p in f.Pads():
        sh=p.GetEffectivePolygon(pcbnew.F_Cu if p.IsOnLayer(pcbnew.F_Cu) else pcbnew.B_Cu).Outline(0)
        g["pads"].append([[n for n,l in L.items() if p.IsOnLayer(l)],p.GetNetname(),[(T(sh.CPoint(k).x),T(sh.CPoint(k).y)) for k in range(sh.PointCount())]])
json.dump(g,open(sys.argv[2],"w"))
