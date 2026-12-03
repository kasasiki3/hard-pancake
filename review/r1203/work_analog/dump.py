import pcbnew, math, sys, collections
b=pcbnew.LoadBoard('kicad/pancake.kicad_pcb')
nets=sys.argv[1:]
mm=pcbnew.ToMM
for t in b.GetTracks():
    n=t.GetNetname()
    if not any(k in n for k in nets): continue
    if t.GetClass()=='PCB_VIA':
        p=t.GetPosition(); print(f"VIA {n} ({mm(p.x):.2f},{mm(p.y):.2f}) d={mm(t.GetDrill()):.2f} w={mm(t.GetWidth()):.2f}")
    else:
        a=t.GetStart(); c=t.GetEnd()
        print(f"TRK {n} {b.GetLayerName(t.GetLayer())} w={mm(t.GetWidth()):.3f} ({mm(a.x):.2f},{mm(a.y):.2f})->({mm(c.x):.2f},{mm(c.y):.2f}) L={mm(t.GetLength()):.2f}")
