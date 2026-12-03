import pcbnew
print(pcbnew.ZONE_CONNECTION_NONE,pcbnew.ZONE_CONNECTION_THERMAL,pcbnew.ZONE_CONNECTION_FULL,pcbnew.ZONE_CONNECTION_INHERITED)
b=pcbnew.LoadBoard("kicad/pancake.kicad_pcb")
mm=pcbnew.ToMM
for f in sorted(b.GetFootprints(), key=lambda f:f.GetReference()):
    r=f.GetReference()
    if r[0] in "QJC" and (r[0]!="C" or int(r[1:])<64) or r in("R11","R13","R15","R50","F1"):
        p=f.GetPosition()
        print(r,f.GetValue(),f.GetFPIDAsString().split(":")[-1],round(mm(p.x),2),round(mm(p.y),2),"rot",f.GetOrientationDegrees(),"layer",b.GetLayerName(f.GetLayer()),"fpzc",f.GetLocalZoneConnection() if hasattr(f,'GetLocalZoneConnection') else '')
        for pd in f.Pads():
            if pd.GetNetname() in("GND","VBUS","BATT-") or "Net-(J" in pd.GetNetname() or "Net-(C4" in pd.GetNetname() or pd.GetNetname().startswith("Net-(Q") or pd.GetNetname().startswith("Net-(R1"):
                bb=pd.GetBoundingBox()
                print("   pad",pd.GetNumber(),pd.GetNetname(),"zc",pd.GetLocalZoneConnection(),"size",round(mm(pd.GetSizeX()),2),round(mm(pd.GetSizeY()),2),"pos",round(mm(pd.GetPosition().x),2),round(mm(pd.GetPosition().y),2),"drill",round(mm(pd.GetDrillSizeX()),2) if pd.GetDrillSizeX() else 0, "attr", pd.GetAttribute())
