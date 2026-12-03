import pcbnew, sys
b=pcbnew.LoadBoard("kicad/pancake.kicad_pcb")
print(b.GetCopperLayerCount())
from collections import Counter
mm=pcbnew.ToMM
print("tracks",len(b.GetTracks()))
c=Counter()
for t in b.GetTracks(): c[(t.GetClass(),b.GetLayerName(t.GetLayer()))]+=1
print(c)
print("zones",len(b.Zones()))
zc=Counter()
for z in b.Zones():
    zc[(z.GetNetname(),b.GetLayerName(z.GetFirstLayer()) if not z.IsOnCopperLayer() or True else '', )]+=1
for k,v in sorted(zc.items()): print(k,v)
bb=b.GetBoardEdgesBoundingBox(); print(mm(bb.GetX()),mm(bb.GetY()),mm(bb.GetWidth()),mm(bb.GetHeight()))
print(len(b.GetFootprints()))
ds=b.GetDesignSettings(); print(mm(ds.GetCurrentTrackWidth()))
