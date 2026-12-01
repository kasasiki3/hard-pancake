# Export board geometry (zone fills, tracks, vias, pads) per copper layer to JSON for analysis outside KiCad
import pcbnew, sys, json
B = pcbnew.LoadBoard(sys.argv[1]); out = sys.argv[2]
def polys_of(sps):
    res=[]
    for i in range(sps.OutlineCount()):
        o=sps.Outline(i)
        pts=[(o.CPoint(j).x/1e6,o.CPoint(j).y/1e6) for j in range(o.PointCount())]
        holes=[]
        for h in range(sps.HoleCount(i)):
            hh=sps.Hole(i,h)
            holes.append([(hh.CPoint(j).x/1e6,hh.CPoint(j).y/1e6) for j in range(hh.PointCount())])
        res.append({"o":pts,"h":holes})
    return res
G={"layers":{}, "fps":[], "vias":[]}
for lname in ["F.Cu","In1.Cu","In2.Cu","B.Cu"]:
    lid=B.GetLayerID(lname)
    L={"zones":[],"tracks":[],"pads":[]}
    for z in B.Zones():
        if not z.IsOnLayer(lid) or z.GetIsRuleArea(): continue
        L["zones"].append({"net":z.GetNetname(),"pri":z.GetAssignedPriority(),"polys":polys_of(z.GetFilledPolysList(lid))})
    for t in B.GetTracks():
        if t.GetClass()=="PCB_TRACK" and t.GetLayer()==lid:
            s,e=t.GetStart(),t.GetEnd()
            L["tracks"].append({"net":t.GetNetname(),"w":t.GetWidth()/1e6,"s":(s.x/1e6,s.y/1e6),"e":(e.x/1e6,e.y/1e6)})
    for f in B.GetFootprints():
        for p in f.Pads():
            if not p.IsOnLayer(lid): continue
            poly=pcbnew.SHAPE_POLY_SET(); p.TransformShapeToPolygon(poly,lid,0,5000,pcbnew.ERROR_INSIDE)
            L["pads"].append({"ref":f.GetReference(),"num":p.GetNumber(),"net":p.GetNetname(),"polys":polys_of(poly),
                              "pos":(p.GetPosition().x/1e6,p.GetPosition().y/1e6),"drill":p.GetDrillSize().x/1e6})
    G["layers"][lname]=L
for t in B.GetTracks():
    if t.GetClass()=="PCB_VIA":
        p=t.GetPosition()
        G["vias"].append({"net":t.GetNetname(),"pos":(p.x/1e6,p.y/1e6),"d":t.GetWidth(pcbnew.F_Cu)/1e6,"drill":t.GetDrill()/1e6})
for f in B.GetFootprints():
    q=f.GetPosition()
    G["fps"].append({"ref":f.GetReference(),"val":f.GetValue(),"pos":(q.x/1e6,q.y/1e6),"rot":f.GetOrientationDegrees(),"layer":B.GetLayerName(f.GetLayer()),
                     "fpid":str(f.GetFPID().GetLibItemName()),"dnp":f.IsDNP() if hasattr(f,"IsDNP") else None,
                     "bom_ex":f.IsExcludedFromBOM(),"pos_ex":f.IsExcludedFromPosFiles()})
json.dump(G,open(out,"w"))
print("ok", sum(len(L["zones"]) for L in G["layers"].values()), len(G["vias"]), len(G["fps"]))
