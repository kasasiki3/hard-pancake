import os, sys, pcbnew
b = pcbnew.LoadBoard(os.path.join(sys.argv[1], "kicad", "pancake.kicad_pcb"))
for ref in ("SW1", "C41", "U10"):
    f = b.FindFootprintByReference(ref)
    q = f.GetPosition(); print(ref, f.GetFPID().GetLibItemName(), "pos", q.x/1e6, q.y/1e6, "rot", f.GetOrientationDegrees())
    for it in f.GraphicalItems():
        L = b.GetLayerName(it.GetLayer())
        if L in ("F.CrtYd", "F.Fab", "F.SilkS", "F.Silkscreen"):
            q = it.GetBoundingBox(); print("   ", L, it.GetClass(), "y %.3f..%.3f x %.3f..%.3f" % (q.GetTop()/1e6, q.GetBottom()/1e6, q.GetLeft()/1e6, q.GetRight()/1e6))
    for p in f.Pads():
        q = p.GetBoundingBox(); print("    pad", p.GetNumber(), "y %.3f..%.3f x %.3f..%.3f" % (q.GetTop()/1e6, q.GetBottom()/1e6, q.GetLeft()/1e6, q.GetRight()/1e6))
