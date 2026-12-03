import pcbnew
b=pcbnew.LoadBoard("kicad/pancake.kicad_pcb")
mm=pcbnew.ToMM
for r in ["Q1","Q2","Q3","Q4","Q5","Q6","Q7","R11","R13","R15","R1","R2","D1","F1","U2","U1"]:
    f=b.FindFootprintByReference(r)
    if not f: continue
    p=f.GetPosition()
    print(r,f.GetValue(),f.GetFPIDAsString().split(":")[-1],round(mm(p.x),2),round(mm(p.y),2),f.GetOrientationDegrees(),b.GetLayerName(f.GetLayer()))
    if r[0] in "QR" and r!="R1" and r!="R2":
        for pd in f.Pads():
            print("   ",pd.GetNumber(),pd.GetNetname(),round(mm(pd.GetPosition().x),2),round(mm(pd.GetPosition().y),2),round(mm(pd.GetSizeX()),2),round(mm(pd.GetSizeY()),2),"zc",pd.GetLocalZoneConnection())
