import pcbnew, json
b=pcbnew.LoadBoard("kicad/pancake.kicad_pcb")
mm=pcbnew.ToMM
out={"layers":{}, "vias":[], "pads":[], "fps":[]}
LN={pcbnew.F_Cu:"F",pcbnew.In1_Cu:"In1",pcbnew.In2_Cu:"In2",pcbnew.B_Cu:"B"}
for l in LN.values(): out["layers"][l]={"zones":[],"tracks":[]}
for z in b.Zones():
    l=z.GetLayer()
    if l not in LN: continue
    fp=z.GetFilledPolysList(l)
    polys=[]
    for i in range(fp.OutlineCount()):
        o=fp.Outline(i)
        ext=[(mm(o.CPoint(k).x),mm(o.CPoint(k).y)) for k in range(o.PointCount())]
        holes=[]
        for h in range(fp.HoleCount(i)):
            hh=fp.Hole(i,h); holes.append([(mm(hh.CPoint(k).x),mm(hh.CPoint(k).y)) for k in range(hh.PointCount())])
        polys.append([ext,holes])
    out["layers"][LN[l]]["zones"].append({"net":z.GetNetname(),"prio":z.GetAssignedPriority(),"polys":polys})
for t in b.GetTracks():
    if t.GetClass()=="PCB_VIA":
        out["vias"].append({"net":t.GetNetname(),"x":mm(t.GetX()),"y":mm(t.GetY()),"d":mm(t.GetWidth(pcbnew.F_Cu)),"drill":mm(t.GetDrillValue())})
    else:
        out["layers"][LN[t.GetLayer()]]["tracks"].append({"net":t.GetNetname(),"x1":mm(t.GetStart().x),"y1":mm(t.GetStart().y),"x2":mm(t.GetEnd().x),"y2":mm(t.GetEnd().y),"w":mm(t.GetWidth())})
for f in b.GetFootprints():
    out["fps"].append({"ref":f.GetReference(),"val":f.GetValue(),"x":mm(f.GetX()),"y":mm(f.GetY()),"rot":f.GetOrientationDegrees(),"layer":"F" if f.GetLayer()==pcbnew.F_Cu else "B"})
    for p in f.Pads():
        d={"ref":f.GetReference(),"num":p.GetNumber(),"net":p.GetNetname(),"x":mm(p.GetX()),"y":mm(p.GetY()),"layers":[LN[l] for l in LN if p.IsOnLayer(l)],"attr":int(p.GetAttribute()),"drill":mm(p.GetDrillSizeX()),"polys":{}}
        for l in LN:
            if p.IsOnLayer(l):
                ps=p.GetEffectivePolygon(l)
                o=ps.Outline(0)
                d["polys"][LN[l]]=[(mm(o.CPoint(k).x),mm(o.CPoint(k).y)) for k in range(o.PointCount())]
        out["pads"].append(d)
json.dump(out,open("review/r1203/work_layout_signal/geom.json","w"))
print(len(out["vias"]),len(out["pads"]))
